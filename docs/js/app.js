/* Frontend logic: sends the text to the Flask REST API with fetch() and renders the JSON response. */
(function () {
  "use strict";

  var API_URL = "/correct";
  var TIMEOUT_MS = 120000;

  var textEl = document.getElementById("text");
  var modeEl = document.getElementById("mode");
  var checkBtn = document.getElementById("check");
  var clearBtn = document.getElementById("clear");
  var copyBtn = document.getElementById("copy");
  var messageEl = document.getElementById("message");
  var counterEl = document.getElementById("counter");
  var outputEl = document.getElementById("output");
  var summaryEl = document.getElementById("summary");
  var fullOriginalEl = document.getElementById("full-original");
  var fullCorrectedEl = document.getElementById("full-corrected");
  var cardsEl = document.getElementById("cards");
  var MAX = Number(textEl.getAttribute("maxlength"));
  var lastCorrected = "";

  /* ---------- small DOM helpers (textContent only, so user text can never inject HTML) ---------- */
  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function showMessage(text, kind) {
    messageEl.textContent = text;
    messageEl.className = "message" + (kind === "info" ? " info" : "");
    messageEl.hidden = false;
  }

  function hideMessage() { messageEl.hidden = true; }

  function setLoading(on) {
    checkBtn.disabled = on;
    checkBtn.classList.toggle("loading", on);
    checkBtn.textContent = on ? "Checking" : "Check Grammar";
  }

  /* Render a sentence as plain text with the edited spans wrapped in <mark>. */
  function renderSegments(target, segments, side) {
    segments.forEach(function (seg) {
      if (seg.edit === null || seg.edit === undefined) {
        target.appendChild(document.createTextNode(seg.text));
        return;
      }
      var trimmed = seg.text.replace(/\s+$/, "");
      var space = seg.text.slice(trimmed.length);
      var mark;
      if (trimmed) {
        mark = el("mark", side === "original" ? "err" : "fix", trimmed);
      } else {
        // empty span: a word is missing in the original / was deleted in the correction
        mark = el("mark", side === "original" ? "gap" : "gone", side === "original" ? "‸" : "∅");
        space = " ";
      }
      mark.title = "Edit " + (seg.edit + 1);
      target.appendChild(mark);
      if (space) target.appendChild(document.createTextNode(space));
    });
  }

  function stat(value, label, kind) {
    var box = el("div", "stat" + (kind ? " " + kind : ""));
    box.appendChild(el("b", "", String(value)));
    box.appendChild(el("span", "", label));
    return box;
  }

  function renderCard(result, index) {
    var card = el("article", "card" + (result.has_error ? "" : " ok"));
    var head = el("div", "card-head");
    head.appendChild(el("span", "num", "Sentence " + (index + 1)));
    if (result.has_error) {
      result.error_categories.forEach(function (c) { head.appendChild(el("span", "badge", c)); });
    } else {
      head.appendChild(el("span", "badge ok", "No error — left unchanged"));
    }
    card.appendChild(head);

    var rows = el("dl", "rows");
    rows.appendChild(el("dt", "", "Original"));
    var o = el("dd"); renderSegments(o, result.original_segments, "original"); rows.appendChild(o);
    rows.appendChild(el("dt", "", "Corrected"));
    var c = el("dd"); renderSegments(c, result.corrected_segments, "corrected"); rows.appendChild(c);
    card.appendChild(rows);

    if (result.errors.length) {
      var table = el("table", "errors");
      var thead = el("thead"), hr = el("tr");
      ["#", "Identified error → correction", "Error category", "Explanation / suggestion"].forEach(function (h) { hr.appendChild(el("th", "", h)); });
      thead.appendChild(hr); table.appendChild(thead);
      var tbody = el("tbody");
      result.errors.forEach(function (e, i) {
        var tr = el("tr");
        tr.appendChild(el("td", "", String(i + 1)));
        var change = el("td", "change");
        change.appendChild(el("mark", e.original_text ? "err" : "gap", e.original_text || "‸ missing"));
        change.appendChild(document.createTextNode(" → "));
        change.appendChild(el("mark", e.corrected_text ? "fix" : "gone", e.corrected_text || "∅ removed"));
        tr.appendChild(change);
        var cat = el("td", "", e.category);
        cat.appendChild(el("span", "src", e.source));
        tr.appendChild(cat);
        tr.appendChild(el("td", "", e.explanation));
        tbody.appendChild(tr);
      });
      table.appendChild(tbody);
      card.appendChild(table);
    }
    if (result.rejected_edits && result.rejected_edits.length) {
      var txt = result.rejected_edits.map(function (r) {
        return "“" + (r.original_text || "∅") + "” → “" + (r.suggested_text || "∅") + "” (" + r.reason + ")";
      }).join("; ");
      card.appendChild(el("p", "note", "Over-correction guard blocked " + result.rejected_edits.length + " model suggestion(s): " + txt));
    }
    return card;
  }

  function render(data) {
    summaryEl.replaceChildren(
      stat(data.summary.sentences, "Sentences"),
      stat(data.summary.sentences_with_errors, "With errors", data.summary.sentences_with_errors ? "bad" : ""),
      stat(data.summary.total_errors, "Errors fixed", data.summary.total_errors ? "bad" : ""),
      stat(data.summary.sentences - data.summary.sentences_with_errors, "Already correct", "good")
    );
    fullOriginalEl.replaceChildren();
    fullCorrectedEl.replaceChildren();
    cardsEl.replaceChildren();
    data.results.forEach(function (r, i) {
      renderSegments(fullOriginalEl, r.original_segments, "original");
      fullOriginalEl.appendChild(document.createTextNode(" "));
      renderSegments(fullCorrectedEl, r.corrected_segments, "corrected");
      fullCorrectedEl.appendChild(document.createTextNode(" "));
      cardsEl.appendChild(renderCard(r, i));
    });
    lastCorrected = data.corrected_text;
    outputEl.hidden = false;
    if (data.summary.total_errors === 0) {
      showMessage("No grammatical errors were found. The text was left unchanged.", "info");
    }
    outputEl.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function isValidResponse(data) {
    return data && Array.isArray(data.results) && data.summary && data.results.every(function (r) {
      return typeof r.original === "string" && typeof r.corrected === "string" &&
        Array.isArray(r.errors) && Array.isArray(r.original_segments) && Array.isArray(r.corrected_segments);
    });
  }

  /* ---------- main action: POST the text as JSON and update the page without reloading ---------- */
  async function checkGrammar() {
    hideMessage();
    var text = textEl.value.trim();
    if (!text) {                                   // empty input
      outputEl.hidden = true;
      showMessage("Please enter at least one sentence before checking.");
      textEl.focus();
      return;
    }
    if (window.GEC_STATIC_DEMO) {                  // GitHub Pages copy: no Flask backend, replay saved API responses
      var saved = window.GEC_STATIC_DEMO[modeEl.value + "|" + text];
      if (saved) { render(saved); } else {
        outputEl.hidden = true;
        showMessage("This GitHub Pages copy is a static demo without the Flask backend: pick one of the example buttons, " +
          "or run the application locally (see the README) to check your own text.", "info");
      }
      return;
    }
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, TIMEOUT_MS);
    setLoading(true);
    try {
      var response = await fetch(API_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ text: text, mode: modeEl.value }),
        signal: controller.signal
      });
      var data = null;
      try { data = await response.json(); } catch (parseError) { data = null; }
      if (!response.ok) {                          // 4xx / 5xx from Flask
        throw new Error((data && data.error) || ("The server returned an error (HTTP " + response.status + ")."));
      }
      if (!isValidResponse(data)) {                // malformed / unexpected JSON
        throw new Error("The server returned an invalid response. Please try again.");
      }
      render(data);
    } catch (err) {
      outputEl.hidden = true;
      if (err.name === "AbortError") {
        showMessage("The request timed out. The server may be busy; please try again.");
      } else if (err instanceof TypeError) {       // network failure: backend not reachable
        showMessage("Cannot connect to the grammar server. Make sure the Flask backend is running and try again.");
      } else {
        showMessage(err.message);
      }
    } finally {
      clearTimeout(timer);
      setLoading(false);
    }
  }

  function clearAll() {
    textEl.value = "";
    updateCounter();
    hideMessage();
    outputEl.hidden = true;
    summaryEl.replaceChildren();
    fullOriginalEl.replaceChildren();
    fullCorrectedEl.replaceChildren();
    cardsEl.replaceChildren();
    lastCorrected = "";
    textEl.focus();
  }

  function updateCounter() { counterEl.textContent = textEl.value.length + " / " + MAX; }

  checkBtn.addEventListener("click", checkGrammar);
  clearBtn.addEventListener("click", clearAll);
  textEl.addEventListener("input", updateCounter);
  textEl.addEventListener("keydown", function (e) {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") checkGrammar();
  });
  document.querySelectorAll(".chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      textEl.value = chip.getAttribute("data-example");
      updateCounter();
      checkGrammar();
    });
  });
  copyBtn.addEventListener("click", function () {
    if (!lastCorrected || !navigator.clipboard) return;
    navigator.clipboard.writeText(lastCorrected).then(function () {
      copyBtn.textContent = "Copied";
      setTimeout(function () { copyBtn.textContent = "Copy"; }, 1500);
    });
  });
  updateCounter();
})();
