/* BLOX STUDIO web: one small script for both pages. No framework, no build. */
(function () {
  "use strict";
  var B = window.BLOX || {};

  function $(id) { return document.getElementById(id); }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined && text !== null) n.textContent = text;
    return n;
  }
  function toast(msg, ok) {
    var t = $("toast");
    if (!t) { alert(msg); return; }
    t.textContent = msg;
    t.className = "toast on" + (ok ? " ok" : "");
    clearTimeout(t._timer);
    t._timer = setTimeout(function () { t.className = "toast"; }, 5200);
  }
  function api(path, body, method) {
    var opts = { method: method || (body ? "POST" : "GET"), headers: {} };
    if (body) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    return fetch(path, opts).then(function (r) {
      return r.json().catch(function () {
        return { ok: false, error: "الخادم مشغول الآن. أعد تحميل الصفحة وحاول مرة أخرى." };
      })
        .then(function (j) { j._status = r.status; return j; });
    });
  }

  /* ------------------------------------------------------------ the strength meter */
  var LABELS = ["ضعيفة", "مقبولة", "جيدة", "قوية"];
  function score(password) {
    var s = 0;
    if (!password) return 0;
    if (password.length >= 8) s++;
    if (password.length >= 12) s++;
    if (/[a-z]/.test(password) && /[A-Z]/.test(password)) s++;
    if (/\d/.test(password) && /[^A-Za-z0-9]/.test(password)) s++;
    return Math.min(4, s);
  }
  function wireMeter(fieldId) {
    var field = $(fieldId), box = $(fieldId + "-meter"), note = $(fieldId + "-note");
    if (!field || !box) return;
    var bars = box.querySelectorAll("i");
    field.addEventListener("input", function () {
      var s = score(field.value);
      for (var i = 0; i < bars.length; i++) bars[i].className = i < s ? "on s" + s : "";
      if (note) note.textContent = field.value ? LABELS[Math.max(0, s - 1)] : "";
    });
  }

  /* ------------------------------------------------------------ login */
  function initLogin() {
    $("loginBtn").addEventListener("click", function () {
      var user = ($("user").value || "").trim();
      var pass = $("pass").value || "";
      if (!user || !pass) { toast("أدخل اسم المستخدم و كلمة السر."); return; }
      var btn = this; btn.disabled = true;
      api("/api/login", { username: user, password: pass }).then(function (j) {
        btn.disabled = false;
        if (j.ok) {
          // the same join gate the bot applies: straight to it when something is missing
          window.location.href = (j.gate && !j.gate.ok) ? "/gate" : "/app";
          return;
        }
        toast(j.error || "تعذّر الدخول.");
      });
    });
    $("pass").addEventListener("keydown", function (e) {
      if (e.key === "Enter") $("loginBtn").click();
    });
  }

  /* ------------------------------------------------------------ app */
  function initNew() {
    var ideas = [], picked = null, seconds = null, costs = {};
    var voice = B.voice || null;

    function money(n) {
      if (n === 1) return "محاولة واحدة";
      if (n === 2) return "محاولتان";
      if (n >= 3 && n <= 10) return n + " محاولات";
      return n + " محاولة";
    }
    function costFor(sec) {
      var keys = Object.keys(costs).map(Number);
      if (!keys.length) return 1;
      var best = keys.reduce(function (a, b) {
        return Math.abs(b - sec) < Math.abs(a - sec) ? b : a;
      });
      return costs[best];
    }

    function drawIdeas() {
      var box = $("ideas");
      box.innerHTML = "";
      ideas.forEach(function (idea, i) {
        var card = el("div", "idea" + (picked === idea.slug ? " sel" : ""));
        card.appendChild(el("div", "n", String(i + 1)));
        var right = el("div");
        right.appendChild(el("div", "t", idea.title + (idea.fresh ? " · جديدة" : "")));
        right.appendChild(el("div", "r", idea.rule || idea.place || ""));
        card.appendChild(right);
        card.addEventListener("click", function () {
          picked = idea.slug;
          seconds = idea.durations[0];
          drawIdeas();
          drawDurations();
        });
        box.appendChild(card);
      });
    }

    function drawDurations() {
      var box = $("durations");
      box.innerHTML = "";
      var idea = ideas.filter(function (i) { return i.slug === picked; })[0];
      if (!idea) return;
      idea.durations.forEach(function (d) {
        var chip = el("button", "chip" + (seconds === d ? " sel" : ""), d + " ثانية");
        chip.addEventListener("click", function () { seconds = d; drawDurations(); });
        box.appendChild(chip);
      });
      if ($("cost")) $("cost").textContent = money(costFor(seconds));
    }

    api("/api/ideas").then(function (j) {
      ideas = j.ideas || [];
      if (ideas.length) { picked = ideas[0].slug; seconds = ideas[0].durations[0]; }
      drawIdeas(); drawDurations();
    });
    api("/api/me").then(function (j) {
      if (j.ok) { costs = j.me.costs || {}; drawDurations(); }
    });

    /* the voice: pick one, hear one, and it is remembered for the next film */
    function markVoice(key) {
      voice = key;
      /* classList, not className: a row being prepared must keep its preparing class */
      Array.prototype.forEach.call(document.querySelectorAll("#voices .voice"), function (row) {
        row.classList.toggle("on", row.getAttribute("data-key") === key);
      });
    }
    Array.prototype.forEach.call(document.querySelectorAll("#voices .voice"), function (row) {
      row.addEventListener("click", function () { markVoice(row.getAttribute("data-key")); });
      row.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); markVoice(row.getAttribute("data-key")); }
      });
    });
    /* hearing a voice: a tap answers at once, and it always ends in sound or a sentence */
    var playingBtn = null, playingAudio = null;

    function stopSound() {
      if (playingAudio) { try { playingAudio.pause(); } catch (e) {} playingAudio = null; }
      if (playingBtn) { playingBtn.classList.remove("playing"); playingBtn = null; }
    }

    function setPreparing(btn, on) {
      var row = btn.closest ? btn.closest(".voice") : null;
      btn.classList.toggle("loading", on);
      btn.disabled = on;
      if (row) row.classList.toggle("preparing", on);
    }

    function playVoice(btn) {
      var key = btn.getAttribute("data-play");
      if (btn._busy) return;                      /* a second tap changes nothing while it works */
      if (playingBtn === btn) { stopSound(); return; }
      stopSound();
      btn._busy = true;
      setPreparing(btn, true);
      markVoice(key);

      var tries = 0;
      var finished = false;

      function release() {
        if (finished) return;
        finished = true;
        btn._busy = false;
        setPreparing(btn, false);
      }

      function attempt() {
        tries++;
        var ctrl = window.AbortController ? new AbortController() : null;
        var timer = setTimeout(function () { if (ctrl) ctrl.abort(); }, 7000);
        var opts = { headers: { "Accept": "audio/ogg" } };
        if (ctrl) opts.signal = ctrl.signal;
        fetch("/api/voice-sample?key=" + encodeURIComponent(key), opts)
          .then(function (r) {
            clearTimeout(timer);
            if (r.status === 202) return { retry: true };
            if (!r.ok) return { failed: true };
            return r.blob().then(function (blob) { return { blob: blob }; });
          })
          .then(function (out) {
            if (out.retry) {
              if (tries < 4) { setTimeout(attempt, 1300); return; }
              release();
              toast("المقطع ما زال يُجهَّز. اضغط الزر بعد لحظات.");
              return;
            }
            if (!out.blob) {
              release();
              toast("تعذّر تجهيز المقطع لهذا الصوت. جرّب صوتًا آخر.");
              return;
            }
            var url = URL.createObjectURL(out.blob);
            var audio = new Audio(url);
            playingAudio = audio;
            playingBtn = btn;
            btn.classList.add("playing");
            audio.onended = function () {
              URL.revokeObjectURL(url);
              if (playingBtn === btn) stopSound();
            };
            audio.onerror = function () {
              URL.revokeObjectURL(url);
              if (playingBtn === btn) stopSound();
              release();
              toast("تعذّر تشغيل هذا المقطع في المتصفح.");
            };
            var played = audio.play();
            release();
            if (played && played.catch) {
              played.catch(function (err) {
                if (playingBtn === btn) stopSound();
                URL.revokeObjectURL(url);
                toast(err && err.name === "NotAllowedError"
                  ? "المتصفح منع تشغيل الصوت. اضغط زر التشغيل مرة أخرى."
                  : "تعذّر تشغيل الصوت في هذا المتصفح.");
              });
            }
          })
          .catch(function () {
            clearTimeout(timer);
            release();
            toast("انتهت مهلة تجهيز المقطع. اضغط الزر مرة أخرى.");
          });
      }

      attempt();
    }

    Array.prototype.forEach.call(document.querySelectorAll("#voices .vplay"), function (btn) {
      btn.addEventListener("click", function (e) {
        e.stopPropagation();
        playVoice(btn);
      });
    });

    /* warm the picker in the background, the chosen voice first, so a tap is usually instant */
    (function warmVoices() {
      var box = $("voices");
      if (!box) return;
      var keys = Array.prototype.map.call(box.querySelectorAll(".vplay"), function (b) {
        return b.getAttribute("data-play");
      });
      var chosen = box.getAttribute("data-default");
      if (chosen && keys.indexOf(chosen) > 0) {
        keys.splice(keys.indexOf(chosen), 1);
        keys.unshift(chosen);
      }
      if (!keys.length) return;
      setTimeout(function () {
        api("/api/voice-samples/warm", { keys: keys }).catch(function () {});
      }, 500);
    })();

    /* one fresh idea, written by the model into the pool the pipeline reads */
    $("ideaBtn").addEventListener("click", function () {
      var btn = this;
      if (btn.disabled) return;
      btn.disabled = true;
      btn.textContent = "جارٍ كتابة فكرة…";
      api("/api/idea", {}).then(function (j) {
        btn.disabled = false;
        btn.textContent = "فكرة جديدة بالذكاء الاصطناعي";
        if (!j.ok) { toast(j.error || "تعذّر توليد فكرة الآن."); return; }
        var fresh = j.idea;
        ideas = [{
          slug: fresh.slug, title: fresh.title, rule: fresh.rule,
          durations: fresh.durations, fresh: true
        }].concat(ideas);
        picked = fresh.slug;
        seconds = (fresh.durations || [20])[0];
        drawIdeas(); drawDurations();
        toast("فكرة جديدة جاهزة: " + fresh.title, true);
      });
    });

    $("makeBtn").addEventListener("click", function () {
      if (!picked || !seconds) { toast("اختر فكرة ومدة."); return; }
      var btn = this; btn.disabled = true;
      api("/api/films", { slug: picked, seconds: seconds, voice: voice }).then(function (j) {
        btn.disabled = false;
        if (j.ok) {
          toast("أُرسل الطلب. نجهّز اللقطات الآن.", true);
          var next = j.job ? "/film/" + j.job : "/videos";
          setTimeout(function () { window.location.href = next; }, 700);
        } else {
          toast(j.error || "تعذّر الإرسال.");
        }
      });
    });

  }

  /* ------------------------------------------------------------ the dashboard */
  function initApp() {
    var ideas = [], picked = null, seconds = null, costs = {}, timer = null;

    function money(n) {
      if (n === 1) return "محاولة واحدة";
      if (n === 2) return "محاولتان";
      if (n >= 3 && n <= 10) return n + " محاولات";
      return n + " محاولة";
    }
    function costFor(sec) {
      var keys = Object.keys(costs).map(Number);
      if (!keys.length) return 1;
      var best = keys.reduce(function (a, b) {
        return Math.abs(b - sec) < Math.abs(a - sec) ? b : a;
      });
      return costs[best];
    }
    function setBalance(me) {
      var n = me.balance;
      if (me.is_owner) {
        if ($("bal")) $("bal").textContent = "غير محدود";
        if ($("balword")) $("balword").textContent = "";
        return;
      }
      if ($("bal")) $("bal").textContent = n;
      if ($("balword")) {
        $("balword").textContent = n === 1 ? "محاولة" : (n === 2 ? "محاولتان" : (n <= 10 ? "محاولات" : "محاولة"));
      }
    }
    function drawIdeas() {
      var box = $("ideas");
      if (!box) return;
      box.innerHTML = "";
      ideas.forEach(function (idea, i) {
        var card = el("div", "idea" + (picked === idea.slug ? " sel" : ""));
        card.appendChild(el("div", "n", String(i + 1)));
        var right = el("div");
        right.appendChild(el("div", "t", idea.title));
        right.appendChild(el("div", "r", idea.rule || idea.place || ""));
        card.appendChild(right);
        card.addEventListener("click", function () {
          picked = idea.slug;
          seconds = idea.durations[0];
          drawIdeas();
          drawDurations();
        });
        box.appendChild(card);
      });
    }
    function drawDurations() {
      var box = $("durations");
      if (!box) return;
      box.innerHTML = "";
      var idea = ideas.filter(function (i) { return i.slug === picked; })[0];
      if (!idea) return;
      idea.durations.forEach(function (d) {
        var chip = el("button", "chip" + (seconds === d ? " sel" : ""), d + " ثانية");
        chip.addEventListener("click", function () { seconds = d; drawDurations(); });
        box.appendChild(chip);
      });
      if ($("cost")) $("cost").textContent = money(costFor(seconds));
    }
    function filmCard(f) {
      var card = el("div", "film");
      var top = el("div", "top");
      var left = el("div");
      left.appendChild(el("div", "name", f.title));
      left.appendChild(el("div", "step", (f.seconds || "") + " ثانية · رقم " + f.id));
      top.appendChild(left);
      top.appendChild(el("span", "badge " + f.status_kind, f.status_text));
      card.appendChild(top);

      if (f.status === "done" && f.video) {
        var v = document.createElement("video");
        v.src = f.url; v.controls = true; v.playsInline = true; v.preload = "metadata";
        card.appendChild(v);
        if (f.meta && (f.meta.title || f.meta.description)) {
          var meta = el("div", "meta");
          if (f.meta.title) meta.appendChild(el("div", null, f.meta.title));
          if (f.meta.description) meta.appendChild(el("div", null, f.meta.description));
          if (f.meta.hashtags) {
            var tags = el("div", null, f.meta.hashtags);
            tags.dir = "ltr";
            tags.style.textAlign = "right";
            meta.appendChild(tags);
          }
          card.appendChild(meta);
        }
        var row = el("div", "row");
        row.style.marginTop = "10px";
        var dl = el("a", "btn ghost sm", "تحميل");
        dl.href = f.url; dl.setAttribute("download", "blox-" + f.id + ".mp4");
        row.appendChild(dl);
        card.appendChild(row);
      } else if (f.status === "failed") {
        var err = el("div", "step");
        err.style.color = "#ffc2c8";
        err.textContent = f.error || "لم يكتمل. جرّب مرة أخرى.";
        card.appendChild(err);
      } else {
        var bar = el("div", "bar");
        var fill = el("i");
        fill.style.width = Math.max(4, Math.min(100, f.progress || 4)) + "%";
        bar.appendChild(fill);
        card.appendChild(bar);
        card.appendChild(el("div", "step", f.step || "في الانتظار"));
        if (f.status === "webprep" || f.status === "web" || f.status === "webrunning" || f.status === "remote") {
          var row2 = el("div", "row");
          row2.style.marginTop = "8px";
          var cancel = el("button", "btn ghost sm", "إلغاء");
          cancel.addEventListener("click", function () {
            api("/api/films/" + f.id + "/cancel", {}).then(function (j) {
              if (j.ok) {
                toast(j.refund ? "تم الإلغاء. أعدنا إليك " + j.refund_text + "." : "تم الإلغاء.", true);
                refresh();
              } else {
                toast(j.error || "تعذّر الإلغاء.");
              }
            });
          });
          row2.appendChild(cancel);
          card.appendChild(row2);
        }
      }
      return card;
    }
    function refresh() {
      api("/api/films").then(function (j) {
        var box = $("films");
        if (!box || !j.ok) return;
        box.innerHTML = "";
        if (!j.films.length) {
          box.appendChild(el("p", "small muted", "ليس لديك أي فيديو بعد. اختر فكرة من الأعلى ثم أرسل."));
        }
        j.films.forEach(function (f) { box.appendChild(filmCard(f)); });
        var busy = j.films.some(function (f) {
          return ["webprep", "web", "webrunning", "remote"].indexOf(f.status) >= 0;
        });
        clearTimeout(timer);
        if (busy) timer = setTimeout(refresh, 5000);
      });
      api("/api/me").then(function (j) {
        if (!j.ok) return;
        setBalance(j.me);
        costs = j.me.costs || costs;
      });
    }

    api("/api/ideas").then(function (j) {
      ideas = j.ideas || [];
      if (ideas.length) { picked = ideas[0].slug; seconds = ideas[0].durations[0]; }
      drawIdeas(); drawDurations();
    });
    api("/api/me").then(function (j) {
      if (j.ok) { costs = j.me.costs || {}; setBalance(j.me); drawDurations(); }
    });
    refresh();

    if ($("makeBtn")) {
      $("makeBtn").addEventListener("click", function () {
        if (!picked || !seconds) { toast("اختر فكرة ومدة."); return; }
        var btn = this; btn.disabled = true;
        api("/api/films", { slug: picked, seconds: seconds }).then(function (j) {
          btn.disabled = false;
          if (j.ok) { toast("أُرسل الطلب. سيظهر الفيلم هنا عند اكتماله.", true); refresh(); }
          else toast(j.error || "تعذّر الإرسال.");
        });
      });
    }
    if ($("redeemBtn")) {
      $("redeemBtn").addEventListener("click", function () {
        var code = ($("code").value || "").trim().toUpperCase();
        if (!code) { toast("أدخل الرمز."); return; }
        api("/api/code", { code: code }).then(function (j) {
          if (j.ok) { toast(j.text || "أُضيفت المحاولات.", true); $("code").value = ""; refresh(); }
          else toast(j.error || "الرمز غير صحيح.");
        });
      });
    }
  }

  /* ------------------------------------------------------------ /attempts */
  function initCredits() {
    function setBalance(me) {
      var n = me.balance;
      if (me.is_owner) {
        if ($("bal")) $("bal").textContent = "غير محدود";
        if ($("balword")) $("balword").textContent = "";
        return;
      }
      if ($("bal")) $("bal").textContent = n;
      if ($("balword")) {
        $("balword").textContent = n === 1 ? "محاولة" : (n === 2 ? "محاولتان" : (n <= 10 ? "محاولات" : "محاولة"));
      }
    }
    function load() {
      api("/api/me").then(function (j) { if (j.ok) setBalance(j.me); });
    }
    load();
    $("redeemBtn").addEventListener("click", function () {
      var code = ($("code").value || "").trim().toUpperCase();
      if (!code) { toast("أدخل الرمز."); return; }
      api("/api/code", { code: code }).then(function (j) {
        if (j.ok) { toast(j.text || "أُضيفت المحاولات.", true); $("code").value = ""; load(); }
        else toast(j.error || "الرمز غير صحيح.");
      });
    });
  }

  /* ------------------------------------------------------------ /videos */
  function initFilms() {
    function filmCard(f) {
      var card = el("div", "film");
      var top = el("div", "top");
      var left = el("div");
      left.appendChild(el("div", "name", f.title));
      left.appendChild(el("div", "step", (f.seconds || "") + " ثانية · رقم " + f.id));
      top.appendChild(left);
      top.appendChild(el("span", "badge " + f.status_kind, f.status_text));
      card.appendChild(top);

      if (f.status === "done" && f.video) {
        var v = document.createElement("video");
        v.src = f.url; v.controls = true; v.playsInline = true; v.preload = "metadata";
        card.appendChild(v);
        if (f.meta && (f.meta.title || f.meta.description)) {
          var meta = el("div", "meta");
          if (f.meta.title) meta.appendChild(el("div", null, f.meta.title));
          if (f.meta.description) meta.appendChild(el("div", null, f.meta.description));
          if (f.meta.hashtags) {
            var tags = el("div", null, f.meta.hashtags);
            tags.dir = "ltr";
            tags.style.textAlign = "right";
            meta.appendChild(tags);
          }
          card.appendChild(meta);
        }
        var row = el("div", "row");
        row.style.marginTop = "10px";
        var dl = el("a", "btn ghost sm", "تحميل");
        dl.href = f.url; dl.setAttribute("download", "blox-" + f.id + ".mp4");
        row.appendChild(dl);
        card.appendChild(row);
      } else if (f.status === "failed") {
        var err = el("div", "step");
        err.style.color = "#ffc2c8";
        err.textContent = f.error || "لم يكتمل. جرّب مرة أخرى.";
        card.appendChild(err);
      } else {
        var bar = el("div", "bar");
        var fill = el("i");
        fill.style.width = Math.max(4, Math.min(100, f.progress || 4)) + "%";
        bar.appendChild(fill);
        card.appendChild(bar);
        card.appendChild(el("div", "step", f.step || "في الانتظار"));
        if (f.status === "webprep" || f.status === "web") {
          var row2 = el("div", "row");
          row2.style.marginTop = "8px";
          var cancel = el("button", "btn ghost sm", "إلغاء");
          cancel.addEventListener("click", function () {
            api("/api/films/" + f.id + "/cancel", {}).then(function (j) {
              if (j.ok) {
                toast(j.refund ? "تم الإلغاء. أعدنا إليك " + j.refund_text + "." : "تم الإلغاء.", true);
                refresh();
              } else {
                toast(j.error || "تعذّر الإلغاء.");
              }
            });
          });
          row2.appendChild(cancel);
          card.appendChild(row2);
        }
      }
      return card;
    }

    var timer = null;
    function refresh() {
      api("/api/films").then(function (j) {
        var box = $("films");
        if (!j.ok) return;
        box.innerHTML = "";
        if (!j.films.length) {
          box.appendChild(el("p", "small muted", "ليس لديك أي فيديو بعد. أنشئ واحدًا من الصفحة الأولى."));
        }
        j.films.forEach(function (f) { box.appendChild(filmCard(f)); });
        var busy = j.films.some(function (f) {
          return ["webprep", "web", "webstills", "webrunning", "webawait"].indexOf(f.status) >= 0;
        });
        clearTimeout(timer);
        if (busy) timer = setTimeout(refresh, 5000);
      });
    }
    refresh();
  }

  /* ------------------------------------------------------------ the film's page */
  function initFilm() {
    var card = $("filmCard");
    if (!card) return;
    var id = card.getAttribute("data-id");
    var timer = null, started = false;

    function draw(f) {
      $("filmState").textContent = f.status_text +
        (f.step && f.step !== f.status_text ? " · " + f.step : "");
      $("filmBar").style.width = (f.status_kind === "done" ? 100 : (f.progress || 0)) + "%";
      var shots = $("filmShots");
      if (f.shots && f.shots.length) {
        if (shots.getAttribute("data-count") !== String(f.shots.length)) {
          shots.innerHTML = "";
          f.shots.forEach(function (src) {
            var img = document.createElement("img");
            img.src = src; img.alt = "لقطة من الفيلم"; img.loading = "lazy";
            shots.appendChild(img);
          });
          shots.setAttribute("data-count", String(f.shots.length));
        }
        shots.hidden = false;
        $("filmHint").hidden = f.status !== "webawait";
      }
      var actions = $("filmActions");
      var startBtn = $("startBtn");
      var preparing = f.status === "webprep" || f.status === "webstills";
      /* the row is up while the stills are being drawn, with the button visibly off and
         a line that says why, so nobody presses a button that cannot work yet */
      actions.hidden = !(f.can_start || preparing);
      if (f.can_start) {
        startBtn.disabled = false;
        startBtn.textContent = f.status === "failed" ? "إعادة الرندر" : "ابدأ الرندر";
        $("filmCost").textContent = "الرندر يستهلك " + f.cost_text +
          " · رصيدك: " + f.balance_text;
      } else if (preparing) {
        startBtn.disabled = true;
        startBtn.textContent = "ابدأ الرندر";
        $("filmCost").textContent =
          "نرسم اللقطات من المشهد نفسه، ويصبح الزر جاهزًا عند ظهورها.";
      } else {
        $("filmCost").textContent = "";
      }
      if (f.video) {
        var v = $("filmVideo");
        if (v.getAttribute("src") !== f.video) v.setAttribute("src", f.video);
        v.hidden = false;
      }
      var err = $("filmError");
      if (f.error) { err.textContent = f.error; err.hidden = false; } else { err.hidden = true; }
      return f;
    }

    function poll() {
      api("/api/films/" + id).then(function (j) {
        clearTimeout(timer);
        if (!j.ok) { $("filmState").textContent = j.error || "تعذّر تحميل الفيلم."; return; }
        var f = draw(j.film);
        var busy = ["webprep", "webstills", "webrunning", "web"].indexOf(f.status) >= 0;
        if (busy && !started) timer = setTimeout(poll, 4000);
      }).catch(function () {
        clearTimeout(timer);
        timer = setTimeout(poll, 6000);
      });
    }

    $("startBtn").addEventListener("click", function () {
      var btn = this;
      if (btn.disabled) return;
      btn.disabled = true;
      btn.textContent = "جارٍ البدء…";
      api("/api/films/" + id + "/start", {}).then(function (j) {
        btn.disabled = false;
        btn.textContent = "ابدأ الرندر";
        if (!j.ok) { toast(j.error || "تعذّر بدء الرندر."); poll(); return; }
        started = true;
        toast("بدأ الرندر. ستجد الفيلم هنا عند انتهائه.", true);
        poll();
      });
    });

    $("backBtn").addEventListener("click", function () {
      var btn = this;
      btn.disabled = true;
      api("/api/films/" + id + "/back", {}).then(function (j) {
        btn.disabled = false;
        if (!j.ok) { toast(j.error || "تعذّر الرجوع."); return; }
        window.location.href = "/new";
      });
    });

    poll();
  }

  /* ------------------------------------------------------------ /account/password */
  function initPassword() {
    wireMeter("new");
    $("passBtn").addEventListener("click", function () {
      var old = $("old").value || "", fresh = $("new").value || "", again = $("new2").value || "";
      if (!old) { toast("أدخل كلمة السر الحالية."); return; }
      if (!fresh) { toast("أدخل كلمة السر الجديدة."); return; }
      if (fresh !== again) { toast("التأكيد لا يطابق كلمة السر الجديدة."); return; }
      var btn = this; btn.disabled = true;
      api("/api/password", { old: old, new: fresh }).then(function (j) {
        btn.disabled = false;
        if (j.ok) {
          toast("تم تغيير كلمة السر. سجّل الدخول من جديد.", true);
          setTimeout(function () { window.location.href = "/"; }, 1400);
          return;
        }
        toast(j.error || "تعذّر التغيير.");
      });
    });
  }

  /* ------------------------------------------------------------ /account/delete */
  function initDelete() {
    $("delBtn").addEventListener("click", function () {
      var pass = $("delpass").value || "";
      if (!pass) { toast("أدخل كلمة السر للتأكيد."); return; }
      if (!window.confirm("حذف الحساب نهائيًا؟ لا يمكن التراجع.")) return;
      var btn = this; btn.disabled = true;
      api("/api/account/delete", { password: pass }).then(function (j) {
        btn.disabled = false;
        if (j.ok) {
          toast("تم حذف الحساب.", true);
          setTimeout(function () { window.location.href = "/?deleted=1"; }, 1200);
          return;
        }
        toast(j.error || "تعذّر الحذف.");
      });
    });
  }

  /* ------------------------------------------------------------ the header menu */
  function initMenu() {
    var btn = $("menuBtn"), sheet = $("menuSheet"), scrim = $("menuScrim");
    if (!btn || !sheet || !scrim) return;
    function open() {
      sheet.hidden = false; scrim.hidden = false;
      btn.setAttribute("aria-expanded", "true");
    }
    function close() {
      sheet.hidden = true; scrim.hidden = true;
      btn.setAttribute("aria-expanded", "false");
    }
    function toggle() { if (sheet.hidden) open(); else close(); }
    btn.addEventListener("click", function (e) { e.preventDefault(); e.stopPropagation(); toggle(); });
    scrim.addEventListener("click", close);
    sheet.addEventListener("click", function (e) {
      // a link leaves anyway; this only closes when the tap lands on the sheet itself
      if (e.target.closest("a")) close();
    });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
    close();
  }

  /* ------------------------------------------------------------ /gate */
  function initGate() {
    var btn = $("gateCheckBtn");
    if (!btn) return;
    btn.addEventListener("click", function () {
      btn.disabled = true;
      btn.textContent = "جارٍ التحقق…";
      api("/api/gate/check", {}).then(function (j) {
        if (j.ok) { toast("تم التحقق. أهلًا بك.", true); setTimeout(function () { window.location.href = "/app"; }, 700); return; }
        btn.disabled = false;
        btn.textContent = "تحققت";
        toast(j.error || "لم تكتمل الشروط بعد.");
        setTimeout(function () { window.location.reload(); }, 900);
      });
    });
  }

  if (B.page === "login") initLogin();
  if (B.page === "app") initApp();
  if (B.page === "new") initNew();
  if (B.page === "credits") initCredits();
  if (B.page === "films") initFilms();
  if (B.page === "film") initFilm();
  if (B.page === "password") initPassword();
  if (B.page === "delete") initDelete();
  if (B.page === "gate") initGate();
  initMenu();
})();
