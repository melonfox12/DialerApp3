function escapeHtml(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function highlightInline(text) {
  let html = escapeHtml(text);
  html = html.replace(
    /【([^】]+)】/g,
    '<span class="call-script-missing-required">【$1】</span>',
  );
  html = html.replace(
    /〔([^〕]+)〕/g,
    '<span class="call-script-missing-optional">〔$1〕</span>',
  );
  html = html.replace(
    /\{\{(\??)([\w_]+)\}\}/g,
    '<span class="call-script-token">{{$1$2}}</span>',
  );
  return html;
}

function emphasizeQuotes(html) {
  return html.replace(/&quot;([^&]*?)&quot;/g, '<span class="call-script-quote">&quot;$1&quot;</span>');
}

function tagLine(kind, indent, innerHtml) {
  const depth = Math.min(4, Math.floor(indent / 2));
  return `<p class="call-script-line call-script-line--${kind}" data-indent="${depth}" style="--script-indent:${depth}">${innerHtml}</p>`;
}

function labeledLine(kind, indent, label, body, { quoteBody = false } = {}) {
  const bodyHtml = quoteBody ? emphasizeQuotes(highlightInline(body)) : highlightInline(body);
  return tagLine(
    kind,
    indent,
    `<span class="call-script-kw-row"><span class="call-script-kw">${escapeHtml(label)}</span></span>`
    + `<span class="call-script-body">${bodyHtml}</span>`,
  );
}

function parseStructuredLine(line) {
  const indent = line.match(/^\s*/)[0].length;
  const trimmed = line.trimStart();
  if (!trimmed) return { kind: "blank", indent };

  const section = trimmed.match(/^##\s+(.+)$/);
  if (section) {
    return { kind: "section", indent, title: section[1] };
  }

  const patterns = [
    { re: /^NOTE:\s*(.*)$/i, kind: "note", label: "NOTE:" },
    { re: /^SAY:\s*(.*)$/i, kind: "say", label: "SAY:", quoteBody: true },
    { re: /^PAUSE:\s*(.*)$/i, kind: "pause", label: "PAUSE:" },
    { re: /^IF:\s*(.*)$/i, kind: "if", label: "IF:", quoteBody: true },
    { re: /^GO:\s*(.*)$/i, kind: "go", label: "GO:" },
    { re: /^END:\s*(.*)$/i, kind: "end", label: "END:" },
    { re: /^LOG:\s*(.*)$/i, kind: "log", label: "LOG:" },
    { re: /^RULE:\s*(.*)$/i, kind: "rule", label: "RULE:" },
  ];

  for (const row of patterns) {
    const match = trimmed.match(row.re);
    if (!match) continue;
    return {
      kind: row.kind,
      indent,
      label: row.label,
      body: match[1] || "",
      quoteBody: Boolean(row.quoteBody),
    };
  }

  const obj = trimmed.match(/^OBJ:\s*(.*)$/i);
  if (obj) {
    const parts = obj[1].split(/\s*\|\|\s*/);
    return {
      kind: "obj",
      indent,
      objection: parts[0] || "",
      response: parts.slice(1).join(" || ") || "",
    };
  }

  return { kind: "text", indent, body: trimmed };
}

function renderLine(parsed) {
  if (parsed.kind === "blank") {
    return '<div class="call-script-line-spacer" aria-hidden="true"></div>';
  }
  if (parsed.kind === "section") {
    return tagLine(
      "section",
      parsed.indent,
      `<span class="call-script-section-title">${highlightInline(parsed.title)}</span>`,
    );
  }
  if (parsed.kind === "obj") {
    const objection = emphasizeQuotes(highlightInline(parsed.objection));
    const response = emphasizeQuotes(highlightInline(parsed.response));
    const responseHtml = parsed.response
      ? `<span class="call-script-body call-script-obj-response">${response}</span>`
      : "";
    return tagLine(
      "obj",
      parsed.indent,
      `<span class="call-script-kw-row"><span class="call-script-kw">OBJ:</span></span>`
      + `<span class="call-script-body call-script-obj-trigger">${objection}</span>`
      + responseHtml,
    );
  }
  if (parsed.label) {
    return labeledLine(parsed.kind, parsed.indent, parsed.label, parsed.body, {
      quoteBody: parsed.quoteBody,
    });
  }
  const body = emphasizeQuotes(highlightInline(parsed.body));
  return tagLine("text", parsed.indent, `<span class="call-script-body">${body}</span>`);
}

function collapseBlankRuns(lines) {
  const out = [];
  let prevBlank = false;
  for (const line of lines) {
    const blank = !String(line).trim();
    if (blank && prevBlank) continue;
    out.push(line);
    prevBlank = blank;
  }
  while (out.length && !String(out[0]).trim()) out.shift();
  while (out.length && !String(out[out.length - 1]).trim()) out.pop();
  return out;
}

function renderLinesHtml(lines) {
  const normalized = collapseBlankRuns(lines).filter((line) => !String(line).trimStart().match(/^##\s+/));
  return normalized.map((line) => renderLine(parseStructuredLine(line))).join("");
}

function wrapPreamble(lines) {
  const body = renderLinesHtml(lines);
  if (!body) return "";
  return `<section class="call-script-preamble" aria-label="Before you dial">${body}</section>`;
}

function wrapSection(title, lines) {
  const body = renderLinesHtml(lines);
  const heading = highlightInline(title);
  return (
    `<section class="call-script-section-block">`
    + `<h4 class="call-script-section-heading">${heading}</h4>`
    + `<div class="call-script-section-lines">${body}</div>`
    + `</section>`
  );
}

/**
 * Turn merged plain-text script into styled HTML for the dialer sidebar.
 */
export function formatCallScriptHtml(source) {
  const text = String(source || "");
  if (!text.trim()) {
    return '<p class="call-script-line call-script-line--empty">No script loaded.</p>';
  }
  const lines = text.split(/\n/);
  const blocks = [];
  let sectionTitle = null;
  let chunk = [];

  function flushSection() {
    if (!sectionTitle) return;
    blocks.push(wrapSection(sectionTitle, chunk));
    sectionTitle = null;
    chunk = [];
  }

  function flushPreamble() {
    if (!chunk.length) return;
    blocks.push(wrapPreamble(chunk));
    chunk = [];
  }

  for (const line of lines) {
    const trimmed = line.trimStart();
    const section = trimmed.match(/^##\s+(.+)$/);
    if (section) {
      if (sectionTitle) flushSection();
      else flushPreamble();
      sectionTitle = section[1];
      continue;
    }
    chunk.push(line);
  }

  if (sectionTitle) flushSection();
  else flushPreamble();

  return `<div class="call-script-formatted-inner">${blocks.join("")}</div>`;
}