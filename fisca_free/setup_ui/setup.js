(function () {
  'use strict';

  var root = document.documentElement;
  var THEME_KEY = 'fisca_setup_theme';

  function storedTheme() {
    try {
      var v = window.localStorage.getItem(THEME_KEY);
      return v === 'light' || v === 'dark' ? v : 'auto';
    } catch (e) {
      return 'auto';
    }
  }

  function applyTheme(v) {
    if (v === 'auto') { root.removeAttribute('data-theme'); } else { root.setAttribute('data-theme', v); }
  }

  var theme = storedTheme();
  applyTheme(theme);

  // Bundled copy of GET /api/meta, used when the page is opened as a file or the server is gone.
  /* fallback-meta:start */
  var FALLBACK_META = {"disclaimer": "NOT TAX ADVICE. Fisca v2 Free is an unofficial estimating tool provided AS IS, without warranty of any kind. Its authors are not accountants. Results may be incomplete or wrong; verify every figure against official CRA / Revenu Quebec / provincial forms or consult a licensed professional before filing. You remain solely responsible for your tax filings, sales tax remittances, and record keeping. Statutory tables are loaded from the bundled JSON files; rules that are not modeled (for example, refundable credits, carry-forwards, or province-specific reductions) are not included in the estimate. All processing happens locally on your machine; nothing is sent over the network.", "jurisdictions": [{"code": "CA-FED", "name": "Canada (Federal, CRA)", "supported_years": [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025], "sales_tax": {"type": "GST", "gst_rate": "0.05", "combined_rate": "0.05", "return_form": "GST34"}, "forms": ["T1", "T2125", "SCHEDULE-8", "GST34"]}, {"code": "CA-ON", "name": "Ontario (CRA ON428)", "supported_years": [2024, 2025], "sales_tax": {"type": "HST", "hst_rate": "0.13", "combined_rate": "0.13", "return_form": "GST34"}, "forms": ["ON428"]}, {"code": "CA-QC", "name": "Quebec (Revenu Quebec)", "supported_years": [2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025], "sales_tax": {"type": "GST+QST", "gst_rate": "0.05", "qst_rate": "0.09975", "combined_rate": "0.14975", "return_form": "FPZ-500"}, "forms": ["TP-1", "TP-80", "FPZ-500"]}], "filing_types": ["sole_proprietor", "individual"], "harnesses": ["claude", "codex", "gemini", "cursor", "opencode", "local-ollama", "standalone-cli"]};
  /* fallback-meta:end */
  /* cca-classes:start */
  var CCA_CLASSES = {"8": "Furniture, tools and general equipment", "10": "Motor vehicles and general electronics", "10.1": "Passenger vehicles over the cost ceiling", "12": "Application software and small tools", "50": "Computers and systems software", "54": "Zero-emission passenger vehicles"};
  /* cca-classes:end */
  /* home-fields:start */
  var HOME_FIELDS = [["heating", "Heating"], ["electricity", "Electricity"], ["insurance", "Home insurance"], ["maintenance", "Maintenance"], ["rent", "Rent"], ["mortgage_interest", "Mortgage interest"], ["property_taxes", "Property taxes"], ["condo_fees", "Condo fees"], ["other", "Other"]];
  /* home-fields:end */

  // Codes that "fisca init --jurisdiction" accepts.
  var INIT_CODES = ['CA-QC', 'CA-ON', 'CA-FED'];
  var TRANSACTIONS = 'inputs/transactions.csv';
  var PROFILE = 'fisca-profile.json';

  // Per-session token from the URL fragment (#t=...). The fragment is never
  // sent to the server in a request line; it is removed from the address bar
  // right away and sent only as the X-Fisca-Token header when saving.
  var SESSION_TOKEN = (function () {
    var m = /(?:^#|&)t=([A-Za-z0-9_-]{16,128})(?:&|$)/.exec(window.location.hash || '');
    if (window.location.hash && window.history && window.history.replaceState) {
      window.history.replaceState(null, '', window.location.pathname + window.location.search);
    }
    return m ? m[1] : '';
  })();

  var FILING_INFO = {
    sole_proprietor: ['Sole proprietor', 'Self-employed business income, reported on form T2125.'],
    individual: ['Individual', 'A personal return.']
  };

  var HARNESS_INFO = {
    'claude': { name: 'Claude Code', kind: 'Cloud model', hint: 'Open this folder in Claude Code and ask it to run the commands.', install: 'claude', start: 'claude', prefix: 'Use the fisca-v2-free skill. ' },
    'codex': { name: 'OpenAI Codex', kind: 'Cloud model', hint: 'Open this folder with the Codex CLI and ask it to run the commands.', install: 'codex', start: 'codex', prefix: 'Follow AGENTS.md. ' },
    'gemini': { name: 'Gemini CLI', kind: 'Cloud model', hint: 'Open this folder with the Gemini CLI and ask it to run the commands.', install: 'gemini', start: 'gemini', prefix: 'Read GEMINI.md and SKILL.md. ' },
    'cursor': { name: 'Cursor', kind: 'Cloud model', hint: 'Open this folder in Cursor and run the commands in its terminal.', install: 'cursor', start: '', prefix: '@fisca ' },
    'opencode': { name: 'OpenCode', kind: 'Cloud or local model', hint: 'Open this folder with opencode and ask it to run the commands.', install: 'opencode', start: 'opencode', prefix: 'Follow AGENTS.md. ' },
    'local-ollama': { name: 'Local model (Ollama)', kind: 'Offline', hint: 'Keep everything offline: pair a local Ollama model with the commands.', install: '', start: 'ollama serve', prefix: 'Follow SKILL.md. Give me one fisca command at a time. ' },
    'standalone-cli': { name: 'Standalone CLI', kind: 'No AI', hint: 'Run the commands directly in your terminal. No model is needed.', install: '', start: '', prefix: '' }
  };

  function $(id) { return document.getElementById(id); }

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) { n.className = cls; }
    if (text !== undefined && text !== null) { n.textContent = text; }
    return n;
  }

  function clear(n) { while (n.firstChild) { n.removeChild(n.firstChild); } }

  function nowStamp() { return new Date().toISOString().replace(/\.\d{3}Z$/, '+00:00'); }

  // "1,200.50" -> "1200.50", ".5" -> "0.5", "007" -> "7". Returns ok=false for anything else.
  function canon(raw) {
    var t = String(raw).replace(/[\s,$]/g, '');
    if (t === '') { return { ok: true, value: '' }; }
    if (!/^(\d{1,12}(\.\d{0,4})?|\.\d{1,4})$/.test(t)) { return { ok: false, value: '' }; }
    var parts = t.split('.');
    var whole = parts[0].replace(/^0+(?=\d)/, '') || '0';
    return { ok: true, value: parts[1] ? whole + '.' + parts[1] : whole };
  }

  function trimNum(x) { return x.toFixed(4).replace(/\.?0+$/, ''); }

  function pct(rate) { return String(Math.round(Number(rate) * 100000) / 1000) + '%'; }

  function validMeta(m) {
    if (!m || typeof m !== 'object' || typeof m.disclaimer !== 'string') { return false; }
    if (!Array.isArray(m.jurisdictions) || !m.jurisdictions.length) { return false; }
    if (!Array.isArray(m.filing_types) || !m.filing_types.length) { return false; }
    if (!Array.isArray(m.harnesses) || !m.harnesses.length) { return false; }
    return m.jurisdictions.every(function (j) {
      return j && typeof j.code === 'string' && typeof j.name === 'string' &&
        Array.isArray(j.supported_years) && j.supported_years.length > 0 &&
        j.supported_years.every(function (y) { return Number.isInteger(y); });
    });
  }

  function init() {
    var meta = FALLBACK_META;
    var served = /^https?:$/.test(window.location.protocol);
    var form = $('setup-form');
    var panels = Array.prototype.slice.call(form.querySelectorAll('.panel'));
    var stepButtons = Array.prototype.slice.call(document.querySelectorAll('.step-btn'));
    var step = 1;
    var createdAt = nowStamp();
    var sel = { jurisdiction: null, year: null, filing: null, harness: null };
    var lastJson = '';
    var lastProfile = null;
    var errors = 0;
    var saving = false;

    // ---------- data helpers ----------
    function jurisdictions() {
      function rank(code) { return code === 'CA-QC' ? 0 : code === 'CA-ON' ? 1 : code === 'CA-FED' ? 99 : 10; }
      return meta.jurisdictions.slice().sort(function (a, b) {
        return rank(a.code) - rank(b.code) || (a.code < b.code ? -1 : 1);
      });
    }

    function current() {
      var list = meta.jurisdictions;
      for (var i = 0; i < list.length; i++) { if (list[i].code === sel.jurisdiction) { return list[i]; } }
      return list[0];
    }

    function salesParts(st) {
      var out = [];
      Object.keys(st || {}).forEach(function (k) {
        if (/_rate$/.test(k) && k !== 'combined_rate') { out.push(k.slice(0, -5).toUpperCase() + ' ' + pct(st[k])); }
      });
      return out;
    }

    function salesName(st) {
      if (!st) { return 'sales tax'; }
      if (st.type === 'HST') { return 'GST/HST'; }
      return String(st.type || 'sales tax').split('+').join(' and ');
    }

    function yearRange(years) {
      var lo = Math.min.apply(null, years), hi = Math.max.apply(null, years);
      return lo === hi ? String(lo) : lo + ' to ' + hi;
    }

    // ---------- builders ----------
    function pick(name, value, title, sub, tag, softTag, checked) {
      var label = el('label', 'pick');
      var input = el('input');
      input.type = 'radio';
      input.name = name;
      input.value = value;
      input.checked = checked;
      var body = el('span', 'pick-body');
      var head = el('span', 'pick-title');
      head.appendChild(el('span', null, title));
      if (tag) { head.appendChild(el('span', 'tag', tag)); }
      if (softTag) { head.appendChild(el('span', 'tag tag-soft', softTag)); }
      body.appendChild(head);
      if (sub) { body.appendChild(el('span', 'pick-sub', sub)); }
      label.appendChild(input);
      label.appendChild(body);
      return label;
    }

    function renderJurisdictions() {
      var list = jurisdictions();
      var codes = list.map(function (j) { return j.code; });
      if (codes.indexOf(sel.jurisdiction) === -1) { sel.jurisdiction = codes.indexOf('CA-QC') !== -1 ? 'CA-QC' : codes[0]; }
      var box = $('jurisdictions');
      clear(box);
      list.forEach(function (j) {
        var bits = [];
        var parts = salesParts(j.sales_tax);
        if (parts.length) { bits.push(parts.join(' + ')); }
        bits.push('Tax years ' + yearRange(j.supported_years));
        if (Array.isArray(j.forms) && j.forms.length) { bits.push('Forms ' + j.forms.join(', ')); }
        box.appendChild(pick('jurisdiction', j.code, j.name, bits.join('  \u00b7  '), j.code, null, j.code === sel.jurisdiction));
      });
    }

    function renderYears(announce) {
      var j = current();
      var years = j.supported_years.slice().sort(function (a, b) { return b - a; });
      var note = '';
      if (years.indexOf(sel.year) === -1) {
        var previous = sel.year;
        sel.year = years[0];
        if (announce && previous !== null) {
          note = 'Tax year set to ' + sel.year + '. ' + j.name + ' supports ' + yearRange(years) + '.';
        }
      }
      var box = $('years');
      clear(box);
      years.forEach(function (y) {
        var label = el('label', 'chipopt');
        var input = el('input');
        input.type = 'radio';
        input.name = 'tax_year';
        input.value = String(y);
        input.checked = y === sel.year;
        label.appendChild(input);
        label.appendChild(el('span', null, String(y)));
        box.appendChild(label);
      });
      $('year-note').textContent = note || (j.name + ' supports tax years ' + yearRange(years) + '.');
    }

    function renderFiling() {
      var list = meta.filing_types;
      if (list.indexOf(sel.filing) === -1) { sel.filing = list.indexOf('sole_proprietor') !== -1 ? 'sole_proprietor' : list[0]; }
      var box = $('filing-types');
      clear(box);
      list.forEach(function (f) {
        var info = FILING_INFO[f] || [f, ''];
        box.appendChild(pick('filing_type', f, info[0], info[1], f, null, f === sel.filing));
      });
    }

    function renderHarnesses() {
      var list = meta.harnesses;
      if (list.indexOf(sel.harness) === -1) { sel.harness = list.indexOf('standalone-cli') !== -1 ? 'standalone-cli' : list[0]; }
      var box = $('harnesses');
      clear(box);
      list.forEach(function (h) {
        var info = HARNESS_INFO[h] || { name: h, kind: '', hint: '' };
        box.appendChild(pick('harness', h, info.name, info.hint, h, info.kind, h === sel.harness));
      });
    }

    function renderSales() {
      var st = current().sales_tax || {};
      var box = $('sales-facts');
      clear(box);
      var parts = salesParts(st);
      [['Regime', parts.length ? parts.join(' + ') : String(st.type || 'Not listed')],
       ['Combined rate', st.combined_rate ? pct(st.combined_rate) : 'Not listed'],
       ['Return form', String(st.return_form || 'Not listed')]].forEach(function (row) {
        var d = el('div');
        d.appendChild(el('span', 'k', row[0]));
        d.appendChild(el('span', 'v', row[1]));
        box.appendChild(d);
      });
      $('registered-label').textContent = 'Registered for ' + salesName(st);
    }

    function renderHomeFields() {
      var box = $('home-fields');
      HOME_FIELDS.forEach(function (f) {
        var label = el('label', 'field');
        label.appendChild(el('span', null, f[1]));
        var input = el('input');
        input.type = 'text';
        input.inputMode = 'decimal';
        input.placeholder = '0.00';
        input.setAttribute('data-ho', f[0]);
        label.appendChild(input);
        box.appendChild(label);
      });
    }

    function field(labelText, input, wide) {
      var label = el('label', wide ? 'field wide' : 'field');
      label.appendChild(el('span', null, labelText));
      label.appendChild(input);
      return label;
    }

    function textInput(key, placeholder, decimal) {
      var input = el('input');
      input.type = 'text';
      if (decimal) { input.inputMode = 'decimal'; }
      input.placeholder = placeholder;
      input.setAttribute('data-a', key);
      return input;
    }

    function addAsset() {
      var box = $('assets');
      var row = el('div', 'asset');
      row.setAttribute('role', 'group');
      var head = el('div', 'asset-head');
      head.appendChild(el('span', 'asset-title', 'Asset'));
      var remove = el('button', 'btn btn-ghost btn-small', 'Remove');
      remove.type = 'button';
      remove.setAttribute('data-remove', '1');
      head.appendChild(remove);
      row.appendChild(head);

      var grid = el('div', 'grid-2');
      var desc = textInput('description', 'Laptop', false);
      desc.maxLength = 120;
      grid.appendChild(field('Description', desc, true));
      var select = el('select');
      select.setAttribute('data-a', 'cca_class');
      Object.keys(CCA_CLASSES).forEach(function (k) {
        var opt = el('option', null, 'Class ' + k + ': ' + CCA_CLASSES[k]);
        opt.value = k;
        if (k === '50') { opt.selected = true; }
        select.appendChild(opt);
      });
      grid.appendChild(field('CCA class', select, true));
      grid.appendChild(field('Cost (CAD)', textInput('cost', '0.00', true), false));
      grid.appendChild(field('Opening UCC (CAD)', textInput('opening_ucc', '0.00', true), false));
      var date = el('input');
      date.type = 'date';
      date.setAttribute('data-a', 'acquisition_date');
      grid.appendChild(field('Acquisition date', date, false));
      grid.appendChild(field('Business use (%)', textInput('business_pct', '100', true), false));
      var check = el('label', 'check wide');
      var aiip = el('input');
      aiip.type = 'checkbox';
      aiip.setAttribute('data-a', 'aiip');
      check.appendChild(aiip);
      check.appendChild(el('span', null, 'Eligible for the Accelerated Investment Incentive (AIIP)'));
      grid.appendChild(check);
      row.appendChild(grid);
      box.appendChild(row);
      numberAssets();
      return row;
    }

    function numberAssets() {
      var rows = $('assets').querySelectorAll('.asset');
      for (var i = 0; i < rows.length; i++) {
        var label = 'Asset ' + (i + 1);
        rows[i].querySelector('.asset-title').textContent = label;
        rows[i].setAttribute('aria-label', label);
        rows[i].querySelector('[data-remove]').setAttribute('aria-label', 'Remove asset ' + (i + 1));
      }
    }

    // ---------- validation ----------
    function mark(input, bad, message) {
      var label = input.closest('.field');
      var err = label.querySelector('.err');
      if (bad) {
        input.setAttribute('aria-invalid', 'true');
        if (!err) { err = el('span', 'err'); label.appendChild(err); }
        err.textContent = message;
      } else {
        input.removeAttribute('aria-invalid');
        if (err) { label.removeChild(err); }
      }
    }

    function amount(input, max) {
      var c = canon(input.value);
      var bad = !c.ok || (max !== undefined && c.value !== '' && Number(c.value) > max);
      mark(input, bad, max !== undefined ? 'Enter a number from 0 to ' + max + '.' : 'Enter an amount such as 1200.50.');
      if (bad) { errors += 1; return ''; }
      return c.value;
    }

    // ---------- profile ----------
    function buildProfile() {
      errors = 0;
      var p = {
        schema_version: 1,
        jurisdiction: sel.jurisdiction,
        tax_year: sel.year,
        filing_type: sel.filing,
        gst_hst_qst_registered: $('registered').checked,
        home_office: $('home-office').checked,
        vehicle: $('vehicle').checked,
        cca_enabled: $('cca').checked,
        multi_currency: $('multi-currency').checked,
        harness: sel.harness,
        disclaimer_accepted: $('accept').checked,
        created_at: createdAt
      };

      var shareText = 'Use the same unit for both areas (sq ft or sq m).';
      if (p.home_office) {
        var officeIn = $('ho-office-area'), homeIn = $('ho-home-area');
        var office = amount(officeIn), home = amount(homeIn);
        var share = '';
        if (office !== '' && home !== '') {
          if (Number(home) <= 0) {
            mark(homeIn, true, 'Enter an area above 0.');
            errors += 1;
          } else if (Number(office) > Number(home)) {
            mark(officeIn, true, 'The office cannot be larger than the home.');
            errors += 1;
          } else {
            share = trimNum(Number(office) / Number(home));
            shareText = 'Business share: ' + pct(share) + ' of your home.';
          }
        } else if (office !== '' || home !== '') {
          shareText = 'Enter both areas to compute the business share.';
        }
        var details = { business_share: share || '0' };
        var any = share !== '';
        HOME_FIELDS.forEach(function (f) {
          var v = amount(form.querySelector('[data-ho="' + f[0] + '"]'));
          if (v !== '') { any = true; }
          details[f[0]] = v || '0';
        });
        if (any) {
          p.home_office_details = details;
          if (share === '') { shareText = 'Enter both areas to compute the business share. Without it the deduction is 0.'; }
        }
      }
      $('share-out').textContent = shareText;

      if (p.cca_enabled) {
        var list = [];
        Array.prototype.forEach.call($('assets').querySelectorAll('.asset'), function (row) {
          function get(key) { return row.querySelector('[data-a="' + key + '"]'); }
          var desc = get('description').value.trim().slice(0, 120);
          var cost = amount(get('cost'));
          var ucc = amount(get('opening_ucc'));
          var use = amount(get('business_pct'), 100);
          var date = get('acquisition_date').value;
          if (!desc && !cost && !ucc) { return; }
          list.push({
            description: desc || 'asset ' + (list.length + 1),
            cca_class: get('cca_class').value,
            cost: cost || '0',
            opening_ucc: ucc || '0',
            disposal_proceeds: '0',
            business_share: use === '' ? '1' : trimNum(Number(use) / 100),
            acquisition_date: /^\d{4}-\d{2}-\d{2}$/.test(date) ? date : null,
            aiip: get('aiip').checked
          });
        });
        if (list.length) { p.capital_assets = list; }
      }
      return p;
    }

    // ---------- output ----------
    function renderJson(pre, text) {
      clear(pre);
      var re = /("(?:\\.|[^"\\])*")(\s*:)?|\b(true|false|null)\b|-?\d+(?:\.\d+)?/g;
      var last = 0, m;
      while ((m = re.exec(text)) !== null) {
        if (m.index > last) { pre.appendChild(document.createTextNode(text.slice(last, m.index))); }
        var cls = m[1] ? (m[2] ? 'tok-k' : 'tok-s') : (m[3] ? 'tok-b' : 'tok-n');
        pre.appendChild(el('span', cls, m[1] ? m[1] : m[0]));
        if (m[2]) { pre.appendChild(document.createTextNode(m[2])); }
        last = re.lastIndex;
      }
      if (last < text.length) { pre.appendChild(document.createTextNode(text.slice(last))); }
    }

    function cmdRow(text) {
      var row = el('div', 'cmd');
      var pre = el('pre');
      // Keep each --flag on one line so a wrap never leaves a bare "--" at a line end.
      text.split(' ').forEach(function (word, i) {
        if (i) { pre.appendChild(document.createTextNode(' ')); }
        if (word.indexOf('--') === 0) { pre.appendChild(el('span', 'flag', word)); } else { pre.appendChild(document.createTextNode(word)); }
      });
      row.appendChild(pre);
      var btn = el('button', 'copy', 'Copy');
      btn.type = 'button';
      btn.setAttribute('data-text', text);
      row.appendChild(btn);
      return row;
    }

    function initCommand(p) {
      var a = ['fisca init --non-interactive', '--jurisdiction ' + p.jurisdiction, '--tax-year ' + p.tax_year, '--filing-type ' + p.filing_type];
      if (p.gst_hst_qst_registered) { a.push('--registered'); }
      if (p.home_office) { a.push('--home-office'); }
      if (p.vehicle) { a.push('--vehicle'); }
      if (p.cca_enabled) { a.push('--cca'); }
      if (p.multi_currency) { a.push('--multi-currency'); }
      a.push('--harness ' + p.harness);
      if (p.disclaimer_accepted) { a.push('--accept-disclaimer'); }
      return a.join(' ');
    }

    function nextCommands(p) {
      var common = ' --profile ' + PROFILE + ' --transactions ' + TRANSACTIONS;
      return [
        'fisca check' + common,
        'fisca compute' + common + ' --json',
        'fisca workbook' + common + ' --out workbooks/review-' + p.tax_year + '.xlsx',
        'fisca privacy-scan .'
      ];
    }

    function renderCli(p) {
      var box = $('cli-init');
      clear(box);
      var note;
      if (INIT_CODES.indexOf(p.jurisdiction) === -1) {
        box.appendChild(el('p', 'hint', 'fisca init accepts only ' + INIT_CODES.join(', ') + '. Use Save or Download for ' + p.jurisdiction + '.'));
        note = '';
      } else {
        box.appendChild(cmdRow(initCommand(p)));
        note = 'Run it inside your workspace folder. fisca init stores the choices only: home office amounts and capital assets stay in the saved or downloaded file.';
        if (!p.disclaimer_accepted) { note += ' The --accept-disclaimer flag appears after you accept the disclaimer in step 1.'; }
      }
      $('cli-note').textContent = note;
      var next = $('cli-next');
      clear(next);
      nextCommands(p).forEach(function (c) { next.appendChild(cmdRow(c)); });
    }

    function harnessPrompt(p, info) {
      return info.prefix + 'My fisca workspace profile is ' + PROFILE + ' (' + p.jurisdiction + ', tax year ' + p.tax_year + ', ' + p.filing_type +
        '). Run fisca doctor, then run fisca check --json --profile ' + PROFILE + ' --transactions ' + TRANSACTIONS +
        ' and explain each flag in plain words. Do not open ' + TRANSACTIONS + ' unless you ask me first. Treat every number as an estimate, not tax advice.';
    }

    function renderPrompt(p) {
      var info = HARNESS_INFO[p.harness] || { name: p.harness, kind: '', hint: '', install: '', start: '', prefix: 'Follow SKILL.md. ' };
      $('prompt-title').textContent = info.name + (info.kind ? ' (' + info.kind + ')' : '');
      $('prompt-hint').textContent = info.hint;
      var box = $('prompt-steps');
      clear(box);
      if (info.install) {
        var folder = '~/tax-' + p.tax_year;
        box.appendChild(el('p', 'cmd-label', 'Install the skill'));
        box.appendChild(cmdRow('python3 harnesses/install.py --target ' + info.install + ' --project ' + folder));
        box.appendChild(el('p', 'hint', 'Run it from your fisca clone. Replace ' + folder + ' with your workspace folder. The folder must already exist.'));
      }
      if (info.start) {
        box.appendChild(el('p', 'cmd-label', 'Start'));
        box.appendChild(cmdRow(info.start));
      }
      if (info.prefix) {
        box.appendChild(el('p', 'cmd-label', 'Prompt'));
        box.appendChild(cmdRow(harnessPrompt(p, info)));
      } else {
        box.appendChild(el('p', 'hint', 'Copy the commands from the CLI tab.'));
      }
    }

    function yesNo(v) { return v ? 'Yes' : 'No'; }

    function renderSummary(p) {
      var j = current();
      var home = yesNo(p.home_office);
      if (p.home_office_details) { home += ', business share ' + pct(p.home_office_details.business_share); }
      var cca = yesNo(p.cca_enabled);
      if (p.capital_assets) { cca += ', ' + p.capital_assets.length + (p.capital_assets.length === 1 ? ' asset' : ' assets'); }
      var filing = (FILING_INFO[p.filing_type] || [p.filing_type])[0];
      var harness = (HARNESS_INFO[p.harness] || { name: p.harness }).name;
      var rows = [
        ['Jurisdiction', j.name + ' (' + p.jurisdiction + ')'],
        ['Tax year', String(p.tax_year)],
        ['Filing type', filing],
        ['Registered for ' + salesName(j.sales_tax), yesNo(p.gst_hst_qst_registered)],
        ['Home office', home],
        ['Vehicle expenses', yesNo(p.vehicle)],
        ['Capital cost allowance', cca],
        ['Multi-currency', yesNo(p.multi_currency)],
        ['Harness', harness],
        ['Disclaimer', p.disclaimer_accepted ? 'Accepted' : 'Not accepted']
      ];
      var box = $('summary');
      clear(box);
      rows.forEach(function (r) {
        var d = el('div');
        d.appendChild(el('dt', null, r[0]));
        d.appendChild(el('dd', null, r[1]));
        box.appendChild(d);
      });
    }

    function setStatus(kind, text) {
      var s = $('save-status');
      s.className = 'status ' + kind;
      s.textContent = text;
      s.hidden = false;
    }

    function renderGate(p) {
      var accepted = p.disclaimer_accepted;
      stepButtons.forEach(function (b) { if (b.getAttribute('data-goto') !== '1') { b.disabled = !accepted; } });
      $('next').disabled = !accepted;
      var hint = '';
      if (!accepted) { hint = 'Accept the disclaimer to continue.'; } else if (errors > 0) { hint = 'Fix the highlighted fields.'; }
      $('gate-hint').textContent = hint;
      var blocked = !accepted || errors > 0;
      $('download').disabled = blocked;
      $('save').disabled = blocked || !served || saving;
      $('json-note').textContent = !accepted ? 'This profile is not valid until you accept the disclaimer.' :
        (errors > 0 ? 'Highlighted fields are left out until you fix them.' : '');
    }

    function update() {
      var p = buildProfile();
      lastProfile = p;
      lastJson = JSON.stringify(p, null, 2) + '\n';
      $('home-details').hidden = !p.home_office;
      $('cca-details').hidden = !p.cca_enabled;
      $('home-qc-note').hidden = p.jurisdiction !== 'CA-QC';
      renderJson($('json-preview'), lastJson);
      renderCli(p);
      renderPrompt(p);
      renderSummary(p);
      renderGate(p);
    }

    function renderAll() {
      renderJurisdictions();
      renderYears(false);
      renderFiling();
      renderHarnesses();
      renderSales();
      update();
    }

    // ---------- navigation ----------
    function go(n, focus) {
      if (n > 1 && !$('accept').checked) { n = 1; }
      step = Math.max(1, Math.min(6, n));
      panels.forEach(function (panel) { panel.hidden = Number(panel.getAttribute('data-step')) !== step; });
      stepButtons.forEach(function (b) {
        var k = Number(b.getAttribute('data-goto'));
        if (k === step) { b.setAttribute('aria-current', 'step'); } else { b.removeAttribute('aria-current'); }
        b.classList.toggle('done', k < step);
      });
      $('back').hidden = step === 1;
      $('next').hidden = step === 6;
      $('next').textContent = step === 5 ? 'Review and save' : 'Continue';
      if (focus) {
        var h = $('h-' + step);
        h.focus();
        h.scrollIntoView({ block: 'start' });
      }
    }

    // ---------- actions ----------
    function legacyCopy(text) {
      var ta = el('textarea', 'clip');
      ta.value = text;
      ta.setAttribute('readonly', '');
      document.body.appendChild(ta);
      ta.select();
      var ok = false;
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      document.body.removeChild(ta);
      return ok;
    }

    function copy(text, btn) {
      function done(ok) {
        btn.textContent = ok ? 'Copied' : 'Copy failed';
        btn.classList.toggle('copied', ok);
        window.setTimeout(function () { btn.textContent = 'Copy'; btn.classList.remove('copied'); }, 1600);
      }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(legacyCopy(text)); });
      } else {
        done(legacyCopy(text));
      }
    }

    function download() {
      if ($('download').disabled) { return; }
      var url = window.URL.createObjectURL(new Blob([lastJson], { type: 'application/json' }));
      var a = el('a', 'clip');
      a.href = url;
      a.download = PROFILE;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.setTimeout(function () { window.URL.revokeObjectURL(url); }, 2000);
      setStatus('ok', 'Downloaded ' + PROFILE + '. Put it in your workspace folder.');
    }

    function save() {
      if ($('save').disabled) { return; }
      saving = true;
      renderGate(lastProfile);
      setStatus('busy', 'Saving...');
      window.fetch('/api/profile', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Fisca-Token': SESSION_TOKEN }, body: JSON.stringify(lastProfile) })
        .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, data: d }; }); })
        .then(function (res) {
          if (res.ok && res.data && res.data.ok) {
            setStatus('ok', 'Saved ' + PROFILE + ' in your workspace. The folders inputs/, workbooks/ and exports/ are ready.');
          } else {
            setStatus('err', 'Not saved: ' + String((res.data && res.data.error) || 'the server refused the profile') + '.');
          }
        })
        .catch(function () {
          setStatus('err', 'Could not reach the local setup server. Check that fisca setup is still running, or use Download.');
        })
        .then(function () { saving = false; renderGate(lastProfile); });
    }

    function selectTab(tab, focus) {
      var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
      tabs.forEach(function (t) {
        var on = t === tab;
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        t.tabIndex = on ? 0 : -1;
        $(t.getAttribute('aria-controls')).hidden = !on;
      });
      if (focus) { tab.focus(); }
    }

    function setTheme(v) {
      theme = v;
      try {
        if (v === 'auto') { window.localStorage.removeItem(THEME_KEY); } else { window.localStorage.setItem(THEME_KEY, v); }
      } catch (e) { /* storage may be unavailable; the choice still applies to this page */ }
      applyTheme(v);
      Array.prototype.forEach.call(document.querySelectorAll('[data-theme-set]'), function (b) {
        b.setAttribute('aria-pressed', b.getAttribute('data-theme-set') === v ? 'true' : 'false');
      });
    }

    // ---------- wiring ----------
    form.addEventListener('submit', function (ev) { ev.preventDefault(); });

    function onFormChange(ev) {
      var t = ev.target;
      if (t.name === 'jurisdiction' && t.checked) {
        sel.jurisdiction = t.value;
        renderYears(true);
        renderSales();
      } else if (t.name === 'tax_year' && t.checked) {
        sel.year = Number(t.value);
      } else if (t.name === 'filing_type' && t.checked) {
        sel.filing = t.value;
      } else if (t.name === 'harness' && t.checked) {
        sel.harness = t.value;
      }
      update();
    }
    form.addEventListener('input', onFormChange);

    form.addEventListener('click', function (ev) {
      var remove = ev.target.closest('[data-remove]');
      if (remove) {
        var row = remove.closest('.asset');
        row.parentNode.removeChild(row);
        numberAssets();
        update();
        $('add-asset').focus();
      }
    });

    $('add-asset').addEventListener('click', function () {
      var row = addAsset();
      update();
      row.querySelector('[data-a="description"]').focus();
    });
    $('cca').addEventListener('change', function () {
      if ($('cca').checked && !$('assets').querySelector('.asset')) { addAsset(); update(); }
    });

    $('next').addEventListener('click', function () { go(step + 1, true); });
    $('back').addEventListener('click', function () { go(step - 1, true); });
    stepButtons.forEach(function (b) {
      b.addEventListener('click', function () { go(Number(b.getAttribute('data-goto')), true); });
    });
    $('save').addEventListener('click', save);
    $('download').addEventListener('click', download);

    document.querySelector('.output').addEventListener('click', function (ev) {
      var btn = ev.target.closest('.copy');
      if (!btn) { return; }
      copy(btn.getAttribute('data-copy') === 'json' ? lastJson : btn.getAttribute('data-text'), btn);
    });

    var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
    tabs.forEach(function (t, i) {
      t.addEventListener('click', function () { selectTab(t, false); });
      t.addEventListener('keydown', function (ev) {
        if (ev.key === 'ArrowRight') { selectTab(tabs[(i + 1) % tabs.length], true); }
        if (ev.key === 'ArrowLeft') { selectTab(tabs[(i + tabs.length - 1) % tabs.length], true); }
      });
    });

    Array.prototype.forEach.call(document.querySelectorAll('[data-theme-set]'), function (b) {
      b.addEventListener('click', function () { setTheme(b.getAttribute('data-theme-set')); });
    });
    setTheme(theme);

    renderHomeFields();
    renderAll();
    go(1, false);

    if (served) {
      window.fetch('/api/meta', { headers: { 'Accept': 'application/json' } })
        .then(function (r) {
          if (!r.ok) { throw new Error('meta'); }
          return r.json();
        })
        .then(function (m) {
          if (!validMeta(m)) { throw new Error('meta'); }
          meta = m;
          $('disclaimer-text').textContent = m.disclaimer;
          if (typeof m.version === 'string') {
            $('version').textContent = 'v' + m.version;
            $('version').hidden = false;
          }
          renderAll();
        })
        .catch(function () {
          $('mode-chip').textContent = 'Bundled defaults';
          $('mode-chip').className = 'chip chip-local chip-file';
        });
    } else {
      $('mode-chip').textContent = 'File mode';
      $('mode-chip').className = 'chip chip-local chip-file';
      setStatus('busy', 'Opened as a file: saving needs the local server. Run fisca setup, or use Download.');
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
