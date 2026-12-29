// StoryLab Copilot: the UI layer, Hebrew first. It displays what the backend sends; it remembers nothing itself.
(() => {
  const $ = (id) => document.getElementById(id);
  const state = { user: null, conversations: [], current: null, image: null, streaming: false };

  // ---------- helpers ----------
  async function api(path, options = {}) {
    const res = await fetch(path, { headers: { "Content-Type": "application/json" }, credentials: "same-origin", ...options });
    // A 401 from the login form itself carries the reason ("סיסמה שגויה."); anywhere else it means the session ended.
    if (res.status === 401 && path !== "/api/login") { showLogin(); throw new Error("צריך להיכנס שוב."); }
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch (_) {}
      throw new Error(detail);
    }
    return res.status === 204 ? null : res.json();
  }
  function render(md) {
    if (window.marked) { try { return marked.parse(md, { breaks: true }); } catch (_) {} }
    const div = document.createElement("div"); div.textContent = md; return div.innerHTML.replace(/\n/g, "<br>");
  }
  function escapeHtml(s) { const d = document.createElement("div"); d.textContent = s; return d.innerHTML; }
  // Hebrew and English share the app: each block takes its direction from its own first letters.
  // Lists and tables get dir, not their items, so items inherit it and a Hebrew list indents on the right.
  function autoDir(root) {
    root.setAttribute("dir", "auto");
    root.querySelectorAll("p,ul,ol,table,h1,h2,h3,h4,h5,h6").forEach((el) => el.setAttribute("dir", "auto"));
    return root;
  }
  function setStatus(text) { $("status").textContent = text || ""; }
  function scrollDown() { const m = $("messages"); m.scrollTop = m.scrollHeight; }

  // ---------- auth ----------
  function showLogin() { $("login").classList.remove("hidden"); $("app").classList.add("hidden"); }
  function showApp() { $("login").classList.add("hidden"); $("app").classList.remove("hidden"); $("who").textContent = state.user ? `שלום, ${state.user.name}` : ""; }

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").textContent = "";
    try {
      state.user = await api("/api/login", { method: "POST", body: JSON.stringify({ name: $("login-name").value.trim(), password: $("login-password").value }) });
      $("login-password").value = "";
      showApp();
      await loadConversations();
    } catch (err) { $("login-error").textContent = err.message; }
  });
  $("logout").addEventListener("click", async () => { await api("/api/logout", { method: "POST" }).catch(() => {}); state.user = null; state.current = null; showLogin(); });

  // ---------- conversations ----------
  async function loadConversations() {
    state.conversations = await api("/api/conversations");
    renderConversations();
    if (state.current) await openConversation(state.current); else renderEmpty();
  }
  function renderConversations() {
    const nav = $("conversations"); nav.innerHTML = "";
    for (const c of state.conversations) {
      const b = document.createElement("button");
      b.textContent = c.title; b.title = c.title; b.dir = "auto";
      if (c.id === state.current) b.classList.add("active");
      b.addEventListener("click", () => openConversation(c.id));
      nav.appendChild(b);
    }
  }
  async function openConversation(id) {
    setNav(false);
    state.current = id;
    const conv = state.conversations.find((c) => c.id === id);
    $("conv-title").textContent = conv ? conv.title : "שיחה";
    renderConversations();
    const messages = await api(`/api/conversations/${id}/messages`);
    const box = $("messages"); box.innerHTML = "";
    for (const m of messages) addBubble(m.role, m.content, { hasImage: m.has_image, time: m.created_at });
    if (!messages.length) renderEmpty();
    scrollDown();
  }
  // Starting questions: Hebrew, or English when the browser is set to English. A question that names a
  // month names one inside the data (shoots from 2025-01 to 2027-02), so its answer does not depend on today.
  // Each one is something the three tools answer: projects_query, lookup_package, log_lead.
  // The phone number has no hyphen: on a narrow screen the line broke after "052-", and in Hebrew that
  // looked like the number was written backwards.
  const STARTERS = {
    he: { lead: "שאלו על הפרויקטים, המחירים והפניות, או צרפו צילום מסך של פנייה.", groups: [
      ["הכנסות ופרויקטים", ["איזה תחום הכניס הכי הרבה בדצמבר 2026?", "הכנסות לפי עיר בספטמבר 2026", "כמה צילומים מתוכננים בינואר 2027, ובאיזה סכום?"]],
      ["חבילות ומחירים", ["כמה עולה הפקת פרסומת?", "מה כלול בריטיינר החודשי לרשתות?", "יש לכם חבילה לצילומי מוצר?"]],
      ["פניות ולקוחות", ["תרשום פנייה: דנה (דמה) מקפה הים (דמה), 0521234567, רוצה סרטון קצר לרשת", "איזה סוג לקוח הכניס הכי הרבה בנובמבר 2026?", "מאיזה מקור הגיעו הכי הרבה פרויקטים באוקטובר 2026?"]],
    ] },
    en: { lead: "Ask about projects, prices and leads, or attach a screenshot of an enquiry.", groups: [
      ["Revenue and projects", ["Which category brought in the most in December 2026?", "Revenue by city in September 2026", "How many shoots are scheduled in January 2027, and for how much?"]],
      ["Packages and prices", ["How much is a commercial production?", "What does the monthly social retainer include?", "Do you have a product photography package?"]],
      ["Leads and clients", ["Log a lead: Dana (mock) from Cafe HaYam (mock), 0521234567, wants a short social video", "Which client type brought in the most in November 2026?", "Which lead source brought the most projects in October 2026?"]],
    ] },
  };
  function renderEmpty() {
    const lang = (navigator.language || "").toLowerCase().startsWith("en") ? "en" : "he";
    const { lead, groups } = STARTERS[lang];
    const box = document.createElement("div"); box.className = "empty"; box.lang = lang; box.dir = lang === "he" ? "rtl" : "ltr";
    const p = document.createElement("p"); p.textContent = lead; box.appendChild(p);
    const grid = document.createElement("div"); grid.className = "hint-groups"; box.appendChild(grid);
    for (const [title, questions] of groups) {
      const group = document.createElement("section"); group.className = "hint-group";
      const h = document.createElement("h3"); h.textContent = title; group.appendChild(h);
      for (const q of questions) {
        const b = document.createElement("button"); b.type = "button"; b.className = "hint"; b.textContent = q;
        b.addEventListener("click", () => { $("input").value = q; $("composer").requestSubmit(); });
        group.appendChild(b);
      }
      grid.appendChild(group);
    }
    $("messages").replaceChildren(box);
  }
  $("new-chat").addEventListener("click", () => { setNav(false); state.current = null; $("conv-title").textContent = "שיחה חדשה"; renderConversations(); renderEmpty(); $("input").focus(); });

  // ---------- phone drawer: under 900 px the sidebar slides in from the menu button ----------
  function setNav(open) { $("app").classList.toggle("nav-open", open); $("menu").setAttribute("aria-expanded", String(open)); }
  $("menu").addEventListener("click", () => setNav(!$("app").classList.contains("nav-open")));
  $("nav-backdrop").addEventListener("click", () => setNav(false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") setNav(false); });

  // ---------- messages ----------
  function addBubble(role, text, { hasImage = false, imageDataUrl = null, time = null } = {}) {
    const div = document.createElement("div");
    div.className = `msg ${role}`;
    const who = role === "user" ? (state.user ? state.user.name : "אני") : "StoryLab Copilot";
    const initial = role === "user" ? who.trim().charAt(0).toUpperCase() : "";  // the assistant's avatar is the logo, in CSS
    const when = time ? new Date(time) : new Date();
    const stamp = when.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    let inner = "";
    if (imageDataUrl) inner += `<img class="img" src="${imageDataUrl}" alt="צילום מסך מצורף">`;
    else if (hasImage) inner += `<span class="chip">📎 צילום מסך</span><br>`;
    inner += role === "user" ? `<p>${escapeHtml(text).replace(/\n/g, "<br>")}</p>` : render(text);
    div.innerHTML = `<div class="avatar ${role}">${initial}</div><div class="msg-body"><div class="msg-head"><span class="author">${escapeHtml(who)}</span>${role === "assistant" ? '<span class="tag">BOT</span>' : ""}<span class="time">${stamp}</span></div><div class="body">${inner}</div></div>`;
    autoDir(div.querySelector(".body"));
    $("messages").appendChild(div);
    const img = div.querySelector("img.img");
    if (img) img.addEventListener("load", scrollDown);  // the photo adds height after it loads
    scrollDown();
    return div;
  }

  // ---------- image attach ----------
  const MAX_IMAGE_BYTES = 5 * 1024 * 1024;  // spec.md §6
  function clearAttachment() { state.image = null; $("image").value = ""; $("attachment").replaceChildren(); $("attachment").classList.add("hidden"); }
  function showAttachment(...nodes) { $("attachment").replaceChildren(...nodes); $("attachment").classList.remove("hidden"); }
  $("attach").addEventListener("click", () => $("image").click());
  $("image").addEventListener("change", () => {
    const file = $("image").files[0];
    if (!file) { clearAttachment(); return; }
    if (file.size > MAX_IMAGE_BYTES) {
      clearAttachment();
      const msg = document.createElement("span"); msg.className = "error"; msg.setAttribute("role", "alert");
      msg.textContent = `הקובץ ${file.name} גדול מ-5 מגה-בייט. צרפו תמונה קטנה יותר.`;
      showAttachment(msg);
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      const dataUrl = reader.result;
      state.image = { media_type: file.type, data: dataUrl.split(",")[1], dataUrl, name: file.name };
      const thumb = document.createElement("img"); thumb.src = dataUrl; thumb.alt = "";
      const name = document.createElement("span"); name.className = "name"; name.textContent = file.name;
      const remove = document.createElement("button"); remove.type = "button"; remove.className = "ghost"; remove.textContent = "✕";
      remove.setAttribute("aria-label", "הסרת הקובץ המצורף");
      remove.addEventListener("click", () => { clearAttachment(); $("input").focus(); });
      showAttachment(thumb, name, remove);
    };
    reader.readAsDataURL(file);
  });

  // ---------- send + stream ----------
  $("input").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("composer").requestSubmit(); } });
  $("input").addEventListener("input", () => { const t = $("input"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight + t.offsetHeight - t.clientHeight, 160) + "px"; });

  $("composer").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (state.streaming) return;
    const text = $("input").value.trim();
    if (!text && !state.image) return;
    const image = state.image;
    $("input").value = ""; $("input").style.height = "auto"; clearAttachment();
    if ($("messages").querySelector(".empty")) $("messages").innerHTML = "";
    addBubble("user", text || "(צילום מסך)", { imageDataUrl: image ? image.dataUrl : null });

    const bot = addBubble("assistant", "");
    const body = bot.querySelector(".body"); body.classList.add("cursor");
    const meta = document.createElement("div"); meta.className = "meta"; bot.querySelector(".msg-body").appendChild(meta);
    state.streaming = true; $("send").disabled = true; setStatus("חושב…");
    let full = "";
    try {
      const res = await fetch("/api/chat", {
        method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: state.current, message: text, image: image ? { media_type: image.media_type, data: image.data } : null }),
      });
      if (!res.ok) { let d = res.statusText; try { d = (await res.json()).detail || d; } catch (_) {} throw new Error(d); }
      const reader = res.body.getReader(); const decoder = new TextDecoder(); let buffer = "";
      while (true) {
        const { value, done } = await reader.read(); if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buffer.indexOf("\n\n")) >= 0) {
          const raw = buffer.slice(0, idx); buffer = buffer.slice(idx + 2);
          const line = raw.split("\n").find((l) => l.startsWith("data: ")); if (!line) continue;
          const ev = JSON.parse(line.slice(6));
          if (ev.type === "meta") { state.current = ev.conversation_id; if (ev.title) $("conv-title").textContent = ev.title; }
          else if (ev.type === "text") { full += ev.text; body.innerHTML = render(full); autoDir(body); scrollDown(); }
          else if (ev.type === "tool") {
            // One chip per call: "⚙ name…" while it runs, then "✓ name: summary" in the same place (no raw input).
            if (ev.status === "start") {
              const c = document.createElement("span"); c.className = "chip tool start"; c.dataset.tool = ev.name; c.textContent = `⚙ ${ev.name}…`;
              meta.appendChild(c); setStatus(`מפעיל את ${ev.name}…`);
            } else {
              const c = meta.querySelector(`.chip.tool.start[data-tool="${CSS.escape(ev.name)}"]`) || meta.appendChild(document.createElement("span"));
              c.className = "chip tool"; delete c.dataset.tool; c.textContent = `✓ ${ev.name}${ev.summary ? ": " + ev.summary : ""}`;
            }
          }
          else if (ev.type === "done") { const u = ev.usage || {}; const c = document.createElement("span"); c.className = "chip"; c.textContent = `${u.input_tokens || 0} in · ${u.output_tokens || 0} out · $${(ev.cost_usd || 0).toFixed(4)}`; meta.appendChild(c); }
          else if (ev.type === "error") { full += `\n\n**שגיאה:** ${ev.message}`; body.innerHTML = render(full); autoDir(body); }
        }
      }
    } catch (err) {
      full += `\n\n**שגיאה:** ${err.message}`; body.innerHTML = render(full); autoDir(body);
    } finally {
      body.classList.remove("cursor"); state.streaming = false; $("send").disabled = false; setStatus("");
      await loadConversationsQuiet();
      if (!$("leads").classList.contains("hidden")) await loadLeads().catch(() => {});  // a turn may have logged one
    }
  });
  async function loadConversationsQuiet() { try { state.conversations = await api("/api/conversations"); renderConversations(); } catch (_) {} }

  // ---------- leads panel ----------
  const STATUS_LABEL = { new: "חדשה", needs_a_look: "צריך בדיקה" };
  function formatDay(iso) {  // "2026-12-29" -> "29.12" (this year) or "29.12.25"
    if (!iso) return "—";
    const [y, m, d] = iso.split("-");
    return `${Number(d)}.${m}` + (Number(y) === new Date().getFullYear() ? "" : `.${y.slice(2)}`);
  }
  function formatBudget(budget) { return budget == null ? "" : `₪${budget.toLocaleString("he-IL")}`; }
  async function loadLeads() {
    const rows = await api("/api/leads");
    $("lead-rows").innerHTML = rows.map((r) => {
      const who = [r.contact_name, r.business].filter(Boolean).map(escapeHtml);
      const service = [r.service, formatBudget(r.budget)].filter(Boolean).map(escapeHtml).join(" · ");
      return `<tr><td>${formatDay(r.follow_up_date)}</td>`
        + `<td dir="auto">${who[0] || "—"}${who[1] ? `<small dir="auto">${who[1]}</small>` : ""}</td>`
        + `<td dir="auto">${service || "—"}</td>`
        + `<td><span class="badge ${escapeHtml(r.status)}">${STATUS_LABEL[r.status] || escapeHtml(r.status)}</span>${r.hot ? '<span class="badge hot">חמה</span>' : ""}</td></tr>`;
    }).join("") || `<tr><td colspan="4"><small>עוד אין פניות.</small></td></tr>`;
  }
  $("toggle-leads").addEventListener("click", async () => { setNav(false); $("leads").classList.toggle("hidden"); if (!$("leads").classList.contains("hidden")) await loadLeads(); });
  $("close-leads").addEventListener("click", () => $("leads").classList.add("hidden"));

  // ---------- boot ----------
  (async () => {
    try { state.user = await api("/api/me"); showApp(); await loadConversations(); }
    catch (_) { showLogin(); }
  })();
})();
