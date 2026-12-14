"""HTTP routes. stdlib only: ThreadingHTTPServer, one handler, JSON APIs.

No framework on purpose: the free box has 256 MB, and a site this size does not
need one. Every response is either a page, a JSON body, a static file or a film.
"""
import asyncio
import hmac
import json
import logging
import mimetypes
import os
import re
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from .. import config, ideas, points, store, style
from . import auth, db, pages, render, settings, shop, tg

log = logging.getLogger(__name__)

COOKIE = "blox_session"
MAX_JSON = 64 * 1024
MAX_UPLOAD = 400 * 1024 * 1024
MAX_STILL = 12 * 1024 * 1024
STATIC_TYPES = {".css": "text/css; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".svg": "image/svg+xml", ".ico": "image/x-icon", ".webmanifest": "application/manifest+json"}

STATUS_TEXT = {
    "webprep": ("بانتظار التجهيز", "wait"),
    "web": ("في الانتظار", "wait"),
    "webstills": ("نرسم اللقطات", "run"),
    "webawait": ("راجع اللقطات", "wait"),
    "webrunning": ("جارٍ الإنتاج", "run"),
    "queued": ("في الانتظار", "wait"),
    "running": ("جارٍ الإنتاج", "run"),
    "awaiting": ("بانتظار موافقتك", "wait"),
    "remote": ("على الخادم", "run"),
    "done": ("جاهز", "done"),
    "failed": ("لم يكتمل", "bad"),
    "canceled": ("أُلغي", "bad"),
}


def _country_list():
    path = settings.STATIC.parent / "countries.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def _ideas_public():
    out = []
    for idea in ideas.catalog():
        out.append({
            "slug": idea["slug"],
            "title": idea.get("title", idea["slug"]),
            "rule": idea.get("rule", ""),
            "place": idea.get("place", ""),
            "durations": idea.get("durations", [20, 30]),
        })
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "BLOX/" + pages.VERSION
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------ plumbing

    def log_message(self, fmt, *args):
        log.debug("%s %s", self.address_string(), fmt % args)

    def _send(self, status, body=b"", ctype="application/json; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, obj, status=200, headers=None):
        self._send(status, json.dumps(obj, ensure_ascii=False), headers=headers)

    def _html(self, text, status=200, headers=None):
        self._send(status, text, "text/html; charset=utf-8", headers)

    def _redirect(self, where, headers=None):
        hdrs = {"Location": where}
        hdrs.update(headers or {})
        self._send(HTTPStatus.SEE_OTHER, b"", "text/plain; charset=utf-8", hdrs)

    def _cookies(self):
        raw = self.headers.get("Cookie") or ""
        out = {}
        for part in raw.split(";"):
            if "=" in part:
                k, v = part.split("=", 1)
                out[k.strip()] = v.strip()
        return out

    def _user(self):
        token = self._cookies().get(COOKIE)
        user = auth.user_from_token(token)
        if not user:
            return None
        return user

    def _secure(self):
        proto = (self.headers.get("X-Forwarded-Proto") or "").lower()
        return proto == "https" or settings.BASE_URL.startswith("https://")

    def _set_session(self, token):
        cookie = "%s=%s; Path=/; HttpOnly; SameSite=Lax; Max-Age=%d" % (
            COOKIE, token, settings.SESSION_DAYS * 86400)
        if self._secure():
            cookie += "; Secure"
        return {"Set-Cookie": cookie}

    def _clear_session(self):
        cookie = "%s=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0" % COOKIE
        if self._secure():
            cookie += "; Secure"
        return {"Set-Cookie": cookie}

    def _same_origin(self):
        origin = self.headers.get("Origin")
        if not origin:
            return True          # same-origin form posts and curl carry no Origin
        host = self.headers.get("Host") or ""
        return origin.split("//", 1)[-1].rstrip("/") == host.rstrip("/")

    def _body(self, limit=MAX_JSON):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            return {}
        if length > limit:
            return None
        raw = self.rfile.read(length)
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return {}

    def _worker_ok(self):
        if not settings.RENDER_KEY:
            self._json({"ok": False, "error": "the render API is closed: set WEB_RENDER_KEY"}, 503)
            return False
        # the runner sends X-Worker-Key for a site film and its stills; the project fetch
        # and the older worker use X-Render-Key. Both are the same secret.
        got = (self.headers.get("X-Worker-Key") or self.headers.get("X-Render-Key") or "")
        if not hmac.compare_digest(got, settings.RENDER_KEY):
            self._json({"ok": False, "error": "bad render key"}, 403)
            return False
        return True

    # ------------------------------------------------------------ verbs

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            self._get()
        except Exception:
            log.exception("GET %s failed", self.path)
            self._json({"ok": False, "error": "خطأ داخلي. أعد المحاولة."}, 500)

    def do_POST(self):
        try:
            self._post()
        except Exception:
            log.exception("POST %s failed", self.path)
            self._json({"ok": False, "error": "خطأ داخلي. أعد المحاولة."}, 500)

    def do_PUT(self):
        try:
            self._put()
        except Exception:
            log.exception("PUT %s failed", self.path)
            self._json({"ok": False, "error": "خطأ داخلي. أعد المحاولة."}, 500)

    # ------------------------------------------------------------ GET

    def _get(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if path in ("/healthz", "/health"):
            return self._json({"ok": True, "version": pages.VERSION,
                               "queue": db.queue_depth(), "render_api": bool(settings.RENDER_KEY)})

        if path.startswith("/static/"):
            return self._static(path[len("/static/"):])

        if path == "/":
            user = self._user()
            if user:
                return self._redirect("/app")
            deleted = (query.get("deleted") or [""])[0] == "1"
            return self._html(pages.login_page(self._activation_link(), self._activation_bot(),
                                               deleted))

        if path == "/shop" or path == "/shop/":
            # the mini app page: public on purpose, nothing here needs an account
            return self._html(pages.shop_page())

        if path == "/app":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(self._app_page(user))

        if path == "/account" or path == "/account/":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(pages.account_page(user))

        if path == "/gate":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(self._gate_page(user))

        if path == "/new":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(self._new_page(user))

        if path == "/attempts":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(self._credits_page(user))

        if path == "/videos":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(pages.films_page(user))

        if path == "/buy":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(pages.buy_page(user))

        if path == "/account/password":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(pages.password_page(user))

        if path == "/account/delete":
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(pages.delete_page(user))

        if path == "/logout":
            token = self._cookies().get(COOKIE)
            if token:
                db.session_drop(token)
            return self._redirect("/", headers=self._clear_session())

        if path == "/api/countries":
            return self._json({"ok": True, "countries": _country_list()})

        if path == "/api/ideas":
            return self._json({"ok": True, "ideas": _ideas_public()})

        if path == "/api/voices":
            user = self._user()
            if not user:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            from .. import voices as _voices

            return self._json({"ok": True, "voices": _voices.describe(),
                               "default": self._voice_for(user)})

        if path == "/api/voice-sample":
            user = self._user()
            if not user:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            key = (query.get("key") or [""])[0]
            return self._voice_sample(key)


        if path == "/api/me":
            user = self._user()
            if not user:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            return self._json({"ok": True, "me": self._me(user)})

        if path == "/api/films":
            user = self._user()
            if not user:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            return self._json({"ok": True, "films": self._films(user)})

        match = re.match(r"^/api/films/(\d+)$", path)
        if match:
            user = self._user()
            if not user:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            return self._film_state(user, int(match.group(1)))

        match = re.match(r"^/film/(\d+)$", path)
        if match:
            user = self._user()
            if not user:
                return self._redirect("/")
            return self._html(self._film_page(user, int(match.group(1))))

        match = re.match(r"^/film/(\d+)/shot/(\d+)\.jpg$", path)
        if match:
            return self._shot_file(int(match.group(1)), int(match.group(2)))

        match = re.match(r"^/api/render/(\d+)/film$", path)
        if match:
            # the bytes a site film was delivered as, for a watch that is not on the box
            # that took the PUT. Worker key only: never a person's session.
            if not self._worker_ok():
                return
            return self._film_bytes(int(match.group(1)))

        match = re.match(r"^/film/(\d+)\.mp4$", path)
        if match:
            return self._film_file(int(match.group(1)))

        # ---- render worker
        if path == "/api/render/claim":
            if not self._worker_ok():
                return
            job = render.claim(self.headers.get("X-Worker") or self.address_string())
            return self._json({"ok": True, "job": job})

        # the queue is part of the path: a bot job and a site job both count from 1, so
        # an id alone could serve one job's project into another job's film
        match = re.match(r"^/api/render/(bot|web)/(\d+)/project\.tar$", path)
        if match:
            queue, job_id = match.group(1), int(match.group(2))
            if not settings.RENDER_KEY:
                return self._json({"ok": False, "error":
                                   "the render API is closed: set WEB_RENDER_KEY"}, 503)
            got = self.headers.get("X-Render-Key") or ""
            if not hmac.compare_digest(got, settings.RENDER_KEY):
                # 401, not 403: the runner reads this as "key missing or wrong"
                # JSON on purpose: the runner reads JSON as the app's own refusal, and an
                # HTML page as a proxy in front of the app
                return self._json({"ok": False, "error": "bad render key"}, 401)
            job = db.job(job_id)
            if not job:
                return self._json({"ok": False, "error":
                                   "no project is stored under that id"}, 404)
            try:
                blob = render.tar_bytes(job)
            except Exception as exc:
                log.warning("project for %s job %s could not be packed: %s", queue, job_id, exc)
                return self._json({"ok": False, "error": str(exc)}, 409)
            log.info("project for %s job %s served: %d bytes", queue, job_id, len(blob))
            return self._send(200, blob, "application/gzip", {
                "Content-Disposition": "attachment; filename=job-%s.tar.gz" % job["id"]})

        return self._send(404, b"not found", "text/plain; charset=utf-8")

    def _static(self, name):
        name = name.split("?")[0]
        if "/" in name or name.startswith(".") or ".." in name:
            return self._send(404, b"not found", "text/plain")
        ext = os.path.splitext(name)[1].lower()
        ctype = STATIC_TYPES.get(ext)
        if not ctype:
            return self._send(404, b"not found", "text/plain")
        path = settings.STATIC / name
        if not path.exists():
            return self._send(404, b"not found", "text/plain")
        data = path.read_bytes()
        return self._send(200, data, ctype, {"Cache-Control": "public, max-age=3600"})

    def _film_file(self, job_id):
        user = self._user()
        if not user:
            return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
        job = db.job(job_id)
        if not job or str(job.get("web_account")) != str(user["user_id"]) or not job.get("video"):
            return self._send(404, b"not found", "text/plain; charset=utf-8")
        path = job["video"]
        if not os.path.exists(path):
            return self._send(404, b"film file is gone", "text/plain; charset=utf-8")
        size = os.path.getsize(path)
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        status = 200
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)$", rng.strip())
            if m:
                if m.group(1):
                    start = int(m.group(1))
                if m.group(2):
                    end = int(m.group(2))
                end = min(end, size - 1)
                if start > end:
                    return self._send(416, b"", "text/plain", {"Content-Range": "bytes */%d" % size})
                status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()
        with open(path, "rb") as fh:
            fh.seek(start)
            left = length
            while left > 0:
                chunk = fh.read(min(262144, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)

    # ------------------------------------------------------------ POST

    def _post(self):
        parsed = urlparse(self.path)
        path = parsed.path
        if not self._same_origin():
            return self._json({"ok": False, "error": "طلب من أصل غير معروف. أعد المحاولة من الموقع."}, 403)

        # ---- render worker: its own key, no session, no origin header
        if path == "/api/render/claim":
            if not self._worker_ok():
                return
            job = render.claim(self.headers.get("X-Worker") or self.address_string())
            return self._json({"ok": True, "job": job})

        match = re.match(r"^/api/render/(\d+)/progress$", path)
        if match:
            if not self._worker_ok():
                return
            body = self._body() or {}
            ok = render.progress(int(match.group(1)), body.get("step") or "", body.get("percent"))
            return self._json({"ok": ok})

        match = re.match(r"^/api/render/(\d+)/fail$", path)
        if match:
            if not self._worker_ok():
                return
            body = self._body() or {}
            render.fail(int(match.group(1)), body.get("error") or "")
            return self._json({"ok": True})

        if path == "/api/shop/me":
            body = self._body() or {}
            person = shop.check_init_data(body.get("initData") or "")
            if not person:
                return self._json({"ok": False, "error": "توقيع غير صالح."}, 401)
            tg_id = str(person.get("id"))
            out = {"ok": True, "balance": points.balance(tg_id),
                   "unlimited": points.is_owner(tg_id)}
            account = db.account_by_tg(tg_id)
            if account:
                out["site_text"] = "ورصيد حسابك في الموقع: %s" % points.word(
                    points.balance(account["user_id"]))
            return self._json(out)

        if path == "/api/login":
            body = self._body() or {}
            account, error = auth.login(body.get("username") or "", body.get("password") or "",
                                        self.address_string())
            if error:
                return self._json({"ok": False, "error": error}, 401)
            token = auth.new_session(account["user_id"], self.headers.get("User-Agent") or "")
            state = self._gate_state(account)
            return self._json({"ok": True, "user": account["display"],
                               "gate": state if not state["ok"] else None},
                              headers=self._set_session(token))

        if path == "/api/auth/logout":
            token = self._cookies().get(COOKIE)
            if token:
                db.session_drop(token)
            return self._json({"ok": True}, headers=self._clear_session())

        if path == "/api/account/delete":
            account = self._user()
            if not account:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            body = self._body() or {}
            error, removed = auth.delete_account(account, body.get("password") or "")
            if not error:
                try:
                    from .. import broadcast

                    broadcast.account_deleted()
                except Exception:
                    log.debug("channel post skipped", exc_info=True)
            if error:
                return self._json({"ok": False, "error": error}, 400)
            log.info("web: account %s deleted itself", account["user_id"])
            return self._json({"ok": True, "removed": len(removed)},
                              headers=self._clear_session())

        if path == "/api/password":
            account = self._user()
            if not account:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            body = self._body() or {}
            error = auth.change_password(account, body.get("old") or "", body.get("new") or "")
            if error:
                return self._json({"ok": False, "error": error}, 400)
            return self._json({"ok": True}, headers=self._clear_session())

        user = self._user()
        if not user:
            return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)

        if path == "/api/gate/check":
            account = self._user()
            if not account:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            return self._gate_check(account)

        if path == "/api/voice-samples/warm":
            account = self._user()
            if not account:
                return self._json({"ok": False, "error": "لم تسجل الدخول."}, 401)
            return self._warm_samples()

        if path == "/api/idea":
            return self._new_idea(user)

        if path == "/api/films":
            return self._create_film(user)
        if path == "/api/code":
            return self._redeem(user)

        match = re.match(r"^/api/films/(\d+)/cancel$", path)
        if match:
            return self._cancel_film(user, int(match.group(1)))

        # the film page's two decisions. Without these the page's buttons posted into a
        # 404 and a person saw "خطأ في الجواب" instead of a render starting.
        match = re.match(r"^/api/films/(\d+)/(start|back)$", path)
        if match:
            job_id = int(match.group(1))
            if match.group(2) == "start":
                return self._start_film(user, job_id)
            return self._back_film(user, job_id)

        return self._json({"ok": False, "error": "not found"}, 404)

    # ------------------------------------------------------------ PUT (film upload)

    def _put(self):
        parsed = urlparse(self.path)
        named = re.match(r"^/api/render/(\d+)/stills/([A-Za-z0-9._-]{1,80})$", parsed.path)
        if named:
            return self._put_still(int(named.group(1)), named.group(2))
        still = re.match(r"^/api/render/(\d+)/shot/(\d+)\.jpg$", parsed.path)
        if still:
            return self._put_still(int(still.group(1)), int(still.group(2)))
        match = re.match(r"^/api/render/(\d+)/film$", parsed.path)
        if not match:
            return self._json({"ok": False, "error": "not found"}, 404)
        if not self._worker_ok():
            return
        job_id = int(match.group(1))
        job = db.job(job_id)
        if not job:
            return self._json({"ok": False, "error": "لا يوجد فيلم بهذا الرقم."}, 404)
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_UPLOAD:
            return self._json({"ok": False, "error": "bad length"}, 411)
        render.FILM_DIR.mkdir(parents=True, exist_ok=True)
        tmp = render.FILM_DIR / ("job-%04d.part" % job_id)
        left = length
        with open(tmp, "wb") as fh:
            while left > 0:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    break
                fh.write(chunk)
                left -= len(chunk)
        if left:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return self._json({"ok": False, "error": "upload cut short"}, 400)
        meta = {}
        raw_meta = self.headers.get("X-Meta")
        if raw_meta:
            import base64

            try:
                meta = json.loads(base64.b64decode(raw_meta).decode("utf-8"))
            except Exception:
                meta = {}
        try:
            render.save_film(job_id, str(tmp), meta)
        except Exception as exc:
            log.exception("saving the film failed")
            return self._json({"ok": False, "error": str(exc)}, 500)
        return self._json({"ok": True, "job": job_id})

    def _put_still(self, job_id, name):
        """One preview still, PUT by the runner: /stills/<name> or the older /shot/<n>.jpg.

        The film page reads these from this disk, so a site preview never needs a chat.
        """
        if not self._worker_ok():
            return
        if not db.job(job_id):
            return self._json({"ok": False, "error": "لا يوجد فيلم بهذا الرقم."}, 404)
        if not name or "/" in str(name) or ".." in str(name):
            return self._json({"ok": False, "error": "bad still name"}, 400)
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0 or length > MAX_STILL:
            return self._json({"ok": False, "error": "bad length"}, 411)
        render.FILM_DIR.mkdir(parents=True, exist_ok=True)
        tmp = render.FILM_DIR / ("job-%04d-still-%s.part" % (job_id, name))
        left = length
        with open(tmp, "wb") as fh:
            while left > 0:
                chunk = self.rfile.read(min(1 << 20, left))
                if not chunk:
                    break
                fh.write(chunk)
                left -= len(chunk)
        if left:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return self._json({"ok": False, "error": "upload cut short"}, 400)
        try:
            kept = render.save_still(job_id, name, str(tmp))
        except Exception as exc:
            log.exception("saving a still failed")
            return self._json({"ok": False, "error": str(exc)}, 500)
        if not kept:
            return self._json({"ok": False, "error": "the still is empty"}, 400)
        return self._json({"ok": True, "job": job_id, "still": str(name)})

    # ------------------------------------------------------------ actions

    def _caps(self, account, seconds):
        """The same fairness the bot applies, for an account that has no chat."""
        from .. import style

        if db.active_for(account["user_id"]):
            return False, "لديك فيلم لم يكتمل بعد. انتظره أو ألغِه."
        if store.user_day_count(account["user_id"]) >= config.DAILY_CAP:
            return False, style.refusal_daily(config.DAILY_CAP)
        depth = db.queue_depth()
        if depth >= config.QUEUE_CAP:
            return False, style.refusal_queue(depth, "ساعة")
        return True, ""

    def _create_film(self, user):
        body = self._body() or {}
        slug = str(body.get("slug") or "").strip()
        try:
            seconds = int(body.get("seconds"))
        except (TypeError, ValueError):
            seconds = 0
        state = self._gate_state(user)
        if not state["ok"]:
            return self._json({"ok": False, "gate": True,
                               "error": "أكمل الانضمام إلى القنوات المطلوبة أولًا.",
                               "buttons": state["buttons"]}, 403)
        idea = ideas.get(slug)
        if not idea:
            return self._json({"ok": False, "error": "اختر فكرة من القائمة."}, 400)
        allowed = idea.get("durations", [20, 30])
        if seconds not in allowed:
            seconds = min(allowed, key=lambda s: abs(s - seconds))
        account_id = user["user_id"]
        ok, why = self._caps(user, seconds)
        if not ok:
            return self._json({"ok": False, "error": why}, 429)
        ok, why = points.can_afford(account_id, seconds)
        if not ok:
            return self._json({"ok": False, "error": why}, 402)
        voice = self._remember_voice(account_id, body.get("voice"))
        job_id = db.job_new(account_id, slug, seconds, voice)
        store.note_user_job(account_id)
        # the attempt is charged when the render starts, not when the film is asked for:
        # the preview is free, and a film he abandons costs nothing
        log.info("web: job %s queued by %s (%s, %ss)", job_id, account_id, slug, seconds)
        return self._json({"ok": True, "job": job_id, "balance": points.balance(account_id),
                           "cost": points.cost_for(seconds)})

    def _redeem(self, user):
        from .. import codes

        body = self._body() or {}
        code = str(body.get("code") or "").strip().upper()
        if not code:
            return self._json({"ok": False, "error": "أدخل الرمز."}, 400)
        status, earned, balance = codes.redeem(code, user["user_id"])
        if status == "ok":
            return self._json({"ok": True, "earned": earned, "balance": balance,
                               "text": style.code_ok(points.word(earned), points.word(balance))})
        text = {
            "used": style.code_used(),
            "expired": style.code_expired(),
            "full": style.code_full(),
            "unknown": style.code_unknown(),
            "limit": style.code_limit(config.FREQ_CODE_DAILY_LIMIT),
        }.get(status, style.code_unknown())
        return self._json({"ok": False, "error": text, "status": status}, 400)

    # ------------------------------------------------------------ views

    def _me(self, user):
        account_id = user["user_id"]
        balance = points.balance(account_id)
        return {
            "user_id": account_id,
            "name": user.get("full_name") or user.get("display"),
            "username": user.get("display"),
            "balance": balance,
            "balance_text": points.word(balance),
            "is_owner": points.is_owner(account_id),
            "grant": points.word(config.POINTS_DAILY_GRANT),
            "costs": config.POINTS_COST_TABLE,
            "queue": db.queue_depth(),
        }

    def _activation_bot(self):
        return db.setting("activation_bot_username") or settings.ACTIVATION_USERNAME or "bot"

    def _activation_link(self):
        return "https://t.me/%s" % self._activation_bot()

    def _film_page(self, user, job_id):
        job = db.job(job_id)
        if not job or str(job.get("web_account")) != str(user["user_id"]):
            return pages.message_page("لا يوجد", "لا يوجد فيلم بهذا الرقم.", "/videos",
                                      "إلى فيديوهاتك")
        idea = ideas.get(job["idea"]) or {}
        return pages.film_page(user, job, idea.get("title") or job["idea"])

    def _film_state(self, user, job_id):
        job = db.job(job_id)
        if not job or str(job.get("web_account")) != str(user["user_id"]):
            return self._json({"ok": False, "error": "لا يوجد فيلم بهذا الرقم."}, 404)
        status, kind = STATUS_TEXT.get(job["status"], (job["status"], "wait"))
        prep = {}
        if job.get("prep"):
            try:
                prep = json.loads(job["prep"]) if isinstance(job["prep"], str) else job["prep"]
            except Exception:
                prep = {}
        shots = ["/film/%d/shot/%d.jpg" % (job["id"], i)
                 for i in range(1, len(render.shots_for(job)) + 1)]
        cost = points.cost_for(job["seconds"])
        return self._json({"ok": True, "film": {
            "id": job["id"],
            "title": (ideas.get(job["idea"]) or {}).get("title") or job["idea"],
            "seconds": job["seconds"],
            "status": job["status"],
            "status_text": status,
            "status_kind": kind,
            "step": job.get("step") or "",
            "progress": job.get("progress") or 0,
            "shots": shots,
            "can_start": job["status"] in ("webawait", "web", "failed"),
            "cost": cost,
            "cost_text": points.word(cost),
            "balance_text": points.word(points.balance(user["user_id"])),
            "video": ("/film/%d.mp4" % job["id"]) if job.get("video") else None,
            # the stored reason is internal; the page gets one Arabic sentence
            "error": "لم يكتمل الفيلم. جرّب مرة أخرى." if job.get("error") else "",
        }})

    def _start_film(self, user, job_id):
        job, error = render.start_film(job_id, user["user_id"])
        if error:
            return self._json({"ok": False, "error": error}, 409)
        return self._json({"ok": True, "film": job["id"], "status": job["status"],
                           "balance_text": points.word(points.balance(user["user_id"]))})

    def _back_film(self, user, job_id):
        job, error = render.back_to_edit(job_id, user["user_id"])
        if error:
            return self._json({"ok": False, "error": error}, 409)
        return self._json({"ok": True, "status": job["status"]})

    def _film_bytes(self, job_id):
        """The finished film as it sits on this disk, for the runner's own watch."""
        path = render.FILM_DIR / ("job-%04d.mp4" % int(job_id))
        if not path.exists() or not path.stat().st_size:
            return self._json({"ok": False, "error": "no film on this box"}, 404)
        try:
            data = path.read_bytes()
        except OSError:
            return self._json({"ok": False, "error": "the film could not be read"}, 500)
        return self._send(200, data, "video/mp4", {"Cache-Control": "no-store"})

    def _shot_file(self, job_id, n):
        user = self._user()
        if not user:
            return self._send(401, b"", "text/plain")
        job = db.job(job_id)
        if not job or str(job.get("web_account")) != str(user["user_id"]):
            return self._send(404, b"not found", "text/plain")
        shots = render.shots_for(job)
        if n < 1 or n > len(shots):
            return self._send(404, b"not found", "text/plain")
        try:
            data = open(shots[n - 1], "rb").read()
        except OSError:
            return self._send(404, b"not found", "text/plain")
        return self._send(200, data, "image/jpeg", {"Cache-Control": "private, max-age=60"})

    def _films(self, user):
        out = []
        catalog = {i["slug"]: i for i in ideas.catalog()}
        for job in db.jobs_for(user["user_id"]):
            idea = catalog.get(job["idea"], {})
            status, kind = STATUS_TEXT.get(job["status"], (job["status"], "wait"))
            meta = {}
            if job.get("meta"):
                try:
                    meta = json.loads(job["meta"])
                except Exception:
                    meta = {}
            out.append({
                "id": job["id"],
                "slug": job["idea"],
                "title": idea.get("title", job["idea"]),
                "seconds": job["seconds"],
                "status": job["status"],
                "status_text": status,
                "status_kind": kind,
                "step": job.get("step") or "",
                "progress": job.get("progress") or 0,
                "created": job["created"],
                "video": bool(job.get("video")) and job["status"] == "done",
                "url": ("/film/%d" % job["id"]),
                "video_url": ("/film/%d.mp4" % job["id"]) if job.get("video") else None,
                "shots": len(render.shots_for(job)),
                # the stored reason is internal; the page gets one Arabic sentence
            "error": "لم يكتمل الفيلم. جرّب مرة أخرى." if job.get("error") else "",
                "meta": {k: meta.get(k) for k in ("title", "description", "hashtags")} if meta else {},
            })
        return out

    def _app_page(self, user):
        user_id = user["user_id"]
        balance = points.balance(user_id)
        return pages.app_page(
            user,
            config.DAILY_CAP,
            self._activation_bot(),
            "غير محدود" if points.is_owner(user_id) else str(balance),
            "+%d كل يوم" % config.POINTS_DAILY_GRANT,
        )

    def _gate_state(self, account):
        """The same gate the bot applies, for this account's Telegram id.

        An account with no Telegram id cannot be checked at all: it fails open, exactly
        like the bot does when a chat has no bot able to read it.
        """
        from .. import gate

        if not gate.enabled():
            return {"on": False, "ok": True, "missing": [], "buttons": []}
        tg_id = (account or {}).get("tg_id")
        if not tg_id:
            log.info("gate: account %s has no Telegram id; letting it through",
                     (account or {}).get("user_id"))
            return {"on": True, "ok": True, "missing": [], "buttons": [],
                    "detail": "no telegram id"}
        try:
            state = asyncio.run(gate.report(int(tg_id)))
        except Exception as exc:
            log.warning("gate: could not check account %s: %s",
                        (account or {}).get("user_id"), exc)
            return {"on": True, "ok": True, "missing": [], "buttons": [],
                    "detail": str(exc)}
        return state

    def _gate_page(self, account):
        state = self._gate_state(account)
        if state["ok"]:
            return pages.message_page("تم التحقق", "حسابك ينتمي إلى كل القنوات المطلوبة.",
                                      "/app", "إلى القائمة")
        return pages.gate_page(account, state.get("buttons") or [])

    def _gate_check(self, account):
        state = self._gate_state(account)
        return self._json({"ok": state["ok"], "missing": state["missing"],
                           "buttons": state["buttons"],
                           "error": None if state["ok"] else "لم تكتمل الشروط بعد."})

    def _voice_for(self, user):
        """The voice this account picked last, or today's default. Read from the catalog."""
        from .. import voices as _voices

        remembered = db.setting("voice:%s" % user["user_id"])
        return _voices.normalize(remembered) or _voices.default_id()

    def _remember_voice(self, account_id, asked):
        """Store the pick so the next film starts with it, and return the id to use."""
        from .. import voices as _voices

        chosen = _voices.normalize(asked)
        if not chosen:
            return self._voice_for({"user_id": account_id})
        db.set_setting("voice:%s" % account_id, chosen)
        return chosen

    def _new_page(self, user):
        from .. import voices as _voices

        return pages.new_page(user, _voices.describe(), self._voice_for(user))

    def _voice_sample(self, key):
        """A short ogg of this voice, cached after the first time it is built.

        A request never waits longer than a few seconds: the build runs in the background,
        and a tap that lands before the sample is ready gets 202 «preparing» instead of a
        request that hangs and a button that looks stuck. The next request finds it cached.
        """
        from .. import samples, voices as _voices

        chosen = _voices.normalize(key)
        if not chosen:
            return self._json({"ok": False, "error": "صوت غير معروف."}, 404)
        path = samples.cached(chosen)
        if path is None:
            samples.start(chosen)
            if not samples.wait(chosen, samples.WAIT_SECONDS):
                log.info("voice sample for %s is still being built", chosen)
                return self._json({"ok": True, "preparing": True, "voice": chosen,
                                   "error": "المقطع يُجهَّز الآن. اضغط الزر مرة أخرى بعد لحظات."},
                                  202)
            path = samples.cached(chosen)
        if path is None:
            return self._json({"ok": False,
                               "error": "تعذّر تجهيز المقطع. جرّب صوتًا آخر."}, 503)
        try:
            data = path.read_bytes()
        except Exception as exc:
            log.warning("voice sample read failed for %s: %s", chosen, exc)
            return self._json({"ok": False, "error": "تعذّر تجهيز المقطع. جرّب صوتًا آخر."}, 503)
        self.send_response(200)
        self.send_header("Content-Type", "audio/ogg")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400")
        self.end_headers()
        self.wfile.write(data)

    def _warm_samples(self):
        """Build the picker's samples in the background, one at a time, ready before a tap."""
        from .. import samples, voices as _voices

        body = self._body() or {}
        keys = body.get("keys") or []
        if not isinstance(keys, list):
            keys = []
        keys = [k for k in keys[:60] if isinstance(k, str)]
        started = samples.warm(keys)
        return self._json({"ok": True, "queued": started,
                           "ready": sum(1 for k in keys
                                        if samples.cached(_voices.normalize(k) or "") is not None)})

    def _cancel_film(self, user, job_id):
        """Cancel before delivery and give the attempts back, the same as a failure."""
        from .. import points as _points

        account_id = user["user_id"]
        job = db.job_cancel(job_id, account_id)
        if not job:
            return self._json({"ok": False,
                               "error": "تعذّر إلغاء هذا الفيلم: لم يبقَ في الانتظار."}, 409)
        back = _points.refund(job)
        try:
            from .. import broadcast

            broadcast.refunded(back)
        except Exception:
            log.debug("channel post skipped", exc_info=True)
        balance = _points.balance(account_id)
        log.info("web: job %s canceled by %s (refund %s)", job_id, account_id, back)
        return self._json({"ok": True, "refund": back, "balance": balance,
                           "refund_text": _points.word(back) if back else "",
                           "balance_text": _points.word(balance)})

    def _new_idea(self, user):
        """One fresh idea, written into the pool the pipeline reads, then handed back."""
        from .. import idea_gen, ideas as _ideas

        account_id = user["user_id"]
        if db.events_count("idea", account_id, 3600) >= 10:
            return self._json({"ok": False,
                               "error": "طلبت أفكارًا كثيرة في وقت قصير. جرّب بعد قليل."}, 429)
        from .. import llm as _llm

        if not _llm.available():
            return self._json({"ok": False,
                               "error": "توليد الأفكار غير مفعّل الآن: لا مفتاح Gemini و لا "
                                        "OpenRouter في البيئة."}, 503)
        before = {i["slug"] for i in _ideas.catalog()}
        failure = ""
        try:
            made = idea_gen.generate(1) or {}
            failure = made.get("error") or ""
            if failure:
                log.warning("idea endpoint: nothing written by %s: %s",
                            made.get("provider") or "no provider", failure)
        except Exception as exc:
            failure = str(exc)
            log.warning("idea generation failed: %s", exc)
        fresh = [i for i in _ideas.catalog() if i["slug"] not in before]
        if not fresh:
            # never an empty success: no new idea means a real reason, said plainly
            return self._json({"ok": False,
                               "error": "لم تُكتب فكرة جديدة: %s" % (failure or "جواب فارغ")[:200]},
                              503)
        db.event_add("idea", account_id)
        idea = fresh[-1]
        meta = idea.get("meta") or {}
        return self._json({"ok": True, "idea": {
            "slug": idea["slug"],
            "title": idea.get("title") or idea["slug"],
            "rule": idea.get("rule", ""),
            "blurb": idea.get("blurb", ""),
            "durations": idea.get("durations", [20, 30]),
            "description": meta.get("description", ""),
            "hashtags": " ".join(meta.get("hashtags") or []),
        }})

    def _credits_page(self, user):
        user_id = user["user_id"]
        balance = points.balance(user_id)
        return pages.credits_page(
            user,
            "غير محدود" if points.is_owner(user_id) else str(balance),
            "+%d كل يوم" % config.POINTS_DAILY_GRANT,
        )
