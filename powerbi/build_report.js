/*
 * build_report.js
 * ---------------
 * Generates the 5 report pages of Qamar_MIS_Dashboard.Report (PBIR).
 * Re-run it after changing the layout:
 *
 *   node powerbi/build_report.js
 *
 * It rewrites definition/pages/** and the custom theme, and leaves the semantic
 * model untouched. Close Power BI Desktop (without saving) before running it.
 */
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const REPORT = path.join(__dirname, 'Qamar_MIS_Dashboard.Report');
const DEF = path.join(REPORT, 'definition');
const PAGES_DIR = path.join(DEF, 'pages');

const SCHEMA = {
  page: 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json',
  pages: 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json',
  visual: 'https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json',
};

// --- palette
const C = {
  canvas: '#F4F5F7', card: '#FFFFFF', ink: '#1E2329', muted: '#6B7280', line: '#ECEEF1',
  orange: '#F07B2F', green: '#22A565', grey: '#9CA3AF', peach: '#F6B48A', mint: '#86D3A9', red: '#D64545',
};
const FONT = { display: 'Segoe UI Semibold', text: 'Segoe UI', strong: 'Segoe UI Semibold' };
const THEME_NAME = 'QamarCleanFinance';
const THEME_FILE = `${THEME_NAME}-3f9b21d6.json`;

// --- helpers
const hex20 = (s) => crypto.createHash('sha1').update(s).digest('hex').slice(0, 20);
const fid = (s) => 'Filter' + crypto.createHash('sha1').update('f:' + s).digest('hex').slice(0, 24);
const lit = (v) => ({ expr: { Literal: { Value: v } } });
const str = (s) => lit(`'${String(s).replace(/'/g, "''")}'`);
const num = (n) => lit(`${n}D`);
const int = (n) => lit(`${n}L`);
const bool = (b) => lit(b ? 'true' : 'false');
const color = (h) => ({ solid: { color: str(h) } });
const snap = (v) => Math.round(v / 8) * 8;

const col = (t, c) => ({ Column: { Expression: { SourceRef: { Entity: t } }, Property: c } });
const meas = (t, m) => ({ Measure: { Expression: { SourceRef: { Entity: t } }, Property: m } });
// "Table[Name]" -> field. Measures are listed in MEASURES so we know which is which.
const MEASURES = new Set();
function loadMeasures() {
  const dir = path.join(__dirname, 'Qamar_MIS_Dashboard.SemanticModel', 'definition', 'tables');
  for (const f of fs.readdirSync(dir)) {
    const txt = fs.readFileSync(path.join(dir, f), 'utf8');
    const table = f.replace(/\.tmdl$/, '');
    for (const m of txt.matchAll(/^\tmeasure ('([^']+)'|(\S+)) =/gm)) MEASURES.add(`${table}[${m[2] || m[3]}]`);
  }
}
function F(ref) {
  const m = ref.match(/^(.+)\[(.+)\]$/);
  if (!m) throw new Error('bad ref ' + ref);
  const [, t, c] = m;
  return { field: MEASURES.has(ref) ? meas(t, c) : col(t, c), table: t, name: c, isMeasure: MEASURES.has(ref) };
}
const proj = (ref, displayName) => {
  const f = F(ref);
  const p = { field: f.field, queryRef: `${f.table}.${f.name}`, nativeQueryRef: f.name };
  if (displayName) p.displayName = displayName;
  return p;
};

// --- grid
const CANVAS = { w: 1920, h: 1080, margin: 32, gutter: 24 };
const colW = (CANVAS.w - 2 * CANVAS.margin - 11 * CANVAS.gutter) / 12;
const rowH = (CANVAS.h - 2 * CANVAS.margin - 11 * CANVAS.gutter) / 12;
function rect([c1, r1, c2, r2]) {
  const x = CANVAS.margin + (c1 - 1) * (colW + CANVAS.gutter);
  const y = CANVAS.margin + (r1 - 1) * (rowH + CANVAS.gutter);
  const w = (c2 - c1) * colW + (c2 - c1 - 1) * CANVAS.gutter;
  const h = (r2 - r1) * rowH + (r2 - r1 - 1) * CANVAS.gutter;
  return { x: snap(x), y: snap(y), width: snap(w), height: snap(h) };
}
// split a region into `of` equal slots along its longer axis
function slot(r, i, of, axis) {
  const horiz = axis ? axis === 'h' : r.width >= r.height;
  const g = CANVAS.gutter;
  if (horiz) {
    const w = (r.width - (of - 1) * g) / of;
    return { x: snap(r.x + (i - 1) * (w + g)), y: r.y, width: snap(w), height: r.height };
  }
  const h = (r.height - (of - 1) * g) / of;
  return { x: r.x, y: snap(r.y + (i - 1) * (h + g)), width: r.width, height: snap(h) };
}

// --- container chrome
function chrome(title, opts = {}) {
  const vco = {
    background: [{ properties: { show: bool(true), color: color(opts.bg || C.card), transparency: num(0) } }],
    border: [{ properties: { show: bool(true), color: color(opts.border || C.line), radius: num(18), width: num(1) } }],
    dropShadow: [{ properties: { show: bool(!opts.noShadow), preset: str('Bottom'), position: str('Outer'), color: color('#1E2329'), transparency: num(93), shadowBlur: num(14), shadowDistance: num(3), shadowSpread: num(0) } }],
    padding: [{ properties: { top: num(opts.pad ?? 16), bottom: num(opts.pad ?? 16), left: num(opts.pad ?? 18), right: num(opts.pad ?? 18) } }],
    visualHeader: [{ properties: { show: bool(false) } }],
    subTitle: [{ properties: { show: bool(false) } }],
  };
  if (title) {
    vco.title = [{ properties: {
      show: bool(true), text: str(title), fontSize: num(14), bold: bool(false),
      fontColor: color(opts.titleColor || C.ink), alignment: str('left'),
      fontFamily: str(FONT.display),
    } }];
  } else {
    vco.title = [{ properties: { show: bool(false) } }];
  }
  return vco;
}

let Z = 1000;
function visual(pageKey, id, pos, body, extra = {}) {
  Z += 100;
  const v = {
    $schema: SCHEMA.visual,
    name: hex20(pageKey + '/' + id),
    position: { x: pos.x, y: pos.y, z: extra.z ?? Z, height: pos.height, width: pos.width, tabOrder: extra.z ?? Z },
    visual: body,
  };
  if (extra.filters) v.filterConfig = { filters: extra.filters };
  if (extra.howCreated) v.howCreated = extra.howCreated;
  return v;
}

// --- filters
function fCompare(id, ref, kind, values, not) {
  const f = F(ref);
  const alias = f.table[0].toLowerCase();
  const inExpr = {
    In: {
      Expressions: [{ Column: { Expression: { SourceRef: { Source: alias } }, Property: f.name } }],
      Values: values.map((v) => [{ Literal: { Value: `'${v}'` } }]),
    },
  };
  return {
    name: fid(id), field: f.field, type: 'Categorical',
    filter: { Version: 2, From: [{ Name: alias, Entity: f.table, Type: 0 }], Where: [{ Condition: not ? { Not: { Expression: inExpr } } : inExpr }] },
    howCreated: 'User',
  };
}
function fBetween(id, ref, lo, hi) {
  const f = F(ref);
  const alias = f.table[0].toLowerCase();
  return {
    name: fid(id), field: f.field, type: 'Advanced',
    filter: {
      Version: 2, From: [{ Name: alias, Entity: f.table, Type: 0 }],
      Where: [{ Condition: { Between: {
        Expression: { Column: { Expression: { SourceRef: { Source: alias } }, Property: f.name } },
        LowerBound: { Literal: { Value: `${lo}L` } }, UpperBound: { Literal: { Value: `${hi}L` } },
      } } }],
    },
    howCreated: 'User',
  };
}
function fTopN(id, ref, byMeasureRef, n) {
  const f = F(ref);
  const m = F(byMeasureRef);
  return {
    name: fid(id), field: f.field, type: 'TopN',
    filter: {
      Version: 2,
      From: [
        { Name: 'subquery', Expression: { Subquery: { Query: {
          Version: 2,
          From: [{ Name: 'c', Entity: f.table, Type: 0 }, { Name: 's', Entity: m.table, Type: 0 }],
          Select: [{ Column: { Expression: { SourceRef: { Source: 'c' } }, Property: f.name }, Name: 'field' }],
          OrderBy: [{ Direction: 2, Expression: { Measure: { Expression: { SourceRef: { Source: 's' } }, Property: m.name } } }],
          Top: n,
        } } }, Type: 2 },
        { Name: 'c', Entity: f.table, Type: 0 },
      ],
      Where: [{ Condition: { In: {
        Expressions: [{ Column: { Expression: { SourceRef: { Source: 'c' } }, Property: f.name } }],
        Table: { SourceRef: { Source: 'subquery' } },
      } } }],
    },
    howCreated: 'User',
  };
}
const TREND_FILTER = (id) => fBetween(id, 'Date[Year Month Key]', 202506, 202611);

// --- visual builders
function textbox(pageKey, id, pos, paragraphs) {
  return visual(pageKey, id, pos, {
    visualType: 'textbox',
    objects: { general: [{ properties: { paragraphs } }] },
    visualContainerObjects: {
      background: [{ properties: { show: bool(false) } }],
      border: [{ properties: { show: bool(false) } }],
      padding: [{ properties: { top: num(0), bottom: num(0), left: num(0), right: num(0) } }],
    },
  });
}
const run = (value, size, clr, family = 'Segoe UI', extra = {}) => ({ value, textStyle: { fontFamily: family, fontSize: `${size}px`, color: clr, ...extra } });

function header(pageKey, pos, title) {
  return textbox(pageKey, 'page_title', pos, [
    { textRuns: [run(title, 26, C.ink, FONT.display)], horizontalTextAlignment: 'left' },
    { textRuns: [run('Qamar Building Supplies Trading LLC (simulated data)  ·  Figures in AED  ·  Period to 30-Nov-2026', 13, C.muted)], horizontalTextAlignment: 'left' },
  ]);
}

function slicerSelection(ref, value) {
  const f = F(ref);
  const colExpr = col(f.table, f.name);
  const v = { Literal: { Value: `'${value}'` } };
  return {
    filter: {
      Version: 2,
      From: [{ Name: 'd', Entity: f.table, Type: 0 }],
      Where: [{
        Condition: { In: { Expressions: [{ Column: { Expression: { SourceRef: { Source: 'd' } }, Property: f.name } }], Values: [[v]] } },
        Annotations: { filterExpressionMetadata: {
          expressions: [colExpr],
          decomposedIdentities: { values: [[{ 0: [v] }]], columns: [{ value: colExpr }] },
          valueMap: [{ 0: value }],
        } },
      }],
    },
  };
}
function slicer(pageKey, id, pos, ref, label, selected) {
  return visual(pageKey, id, pos, {
    visualType: 'slicer',
    query: { queryState: { Values: { projections: [proj(ref)] } } },
    objects: {
      data: [{ properties: { mode: str('Dropdown') } }],
      ...(selected ? { general: [{ properties: { filter: slicerSelection(ref, selected) } }] } : {}),
      header: [{ properties: { show: bool(true), text: str(label), fontColor: color(C.muted), textSize: num(10) } }],
      items: [{ properties: { fontColor: color(C.ink), textSize: num(11) } }],
    },
    visualContainerObjects: {
      background: [{ properties: { show: bool(true), color: color(C.card), transparency: num(0) } }],
      border: [{ properties: { show: bool(true), color: color(C.line), radius: num(10), width: num(1) } }],
      padding: [{ properties: { top: num(8), bottom: num(8), left: num(10), right: num(10) } }],
      visualHeader: [{ properties: { show: bool(false) } }],
      title: [{ properties: { show: bool(false) } }],
    },
  });
}

// KPI card. opts.dark = white text on charcoal.
function card(pageKey, id, pos, ref, label, opts = {}) {
  const valueColor = opts.valueColor || (opts.dark ? '#FFFFFF' : C.ink);
  const labelColor = opts.dark ? '#C9CDD3' : C.muted;
  const vfs = opts.valueSize || 30;
  return visual(pageKey, id, pos, {
    visualType: 'cardVisual',
    query: { queryState: { Data: { projections: [proj(ref, label)] } } },
    objects: {
      value: [{ properties: { fontSize: num(vfs), fontColor: color(valueColor), fontFamily: str(FONT.display), ...(opts.units !== undefined ? { labelDisplayUnits: str(String(opts.units)) } : {}), ...(opts.dp !== undefined ? { labelPrecision: int(opts.dp) } : {}) }, selector: { id: 'default' } }],
      label: [{ properties: { show: bool(true), fontSize: num(opts.labelSize || 12), fontColor: color(labelColor), position: str('aboveValue') }, selector: { id: 'default' } }],
      padding: [{ properties: { paddingUniform: num(8) }, selector: { id: 'default' } }],
      layout: [{ properties: { paddingUniform: num(0), alignment: str('left') }, selector: { id: 'default' } }],
      fillCustom: [
        { properties: { show: bool(true) } },
        { properties: { show: bool(true), fillColor: color(opts.dark || opts.transparent ? C.ink : C.card), transparency: num(0) }, selector: { id: 'default' } },
      ],
      outline: [
        { properties: { show: bool(false) } },
        { properties: { show: bool(false) }, selector: { id: 'default' } },
      ],
      cardCalloutArea: [{ properties: { show: bool(false) } }],
      ...(opts.accent ? { accentBar: [{ properties: { show: bool(true), position: str('Left'), width: num(4), color: color(opts.accent) }, selector: { id: 'default' } }] } : {}),
    },
    visualContainerObjects: {
      ...chrome(null, { bg: opts.transparent ? C.ink : (opts.dark ? C.ink : C.card), border: opts.transparent ? C.ink : C.line, pad: 12, noShadow: opts.transparent }),
      ...(opts.transparent ? { background: [{ properties: { show: bool(false) } }], border: [{ properties: { show: bool(false) } }] } : {}),
      spacing: [{ properties: { customizeSpacing: bool(true), verticalSpacing: num(4) }, selector: { id: 'default' } }],
    },
  });
}

function seriesColors(refs, colors) {
  return refs.map((r, i) => {
    const f = F(r);
    return { properties: { fill: color(colors[i]) }, selector: { metadata: `${f.table}.${f.name}` } };
  });
}
function axisObjs(showValueAxis = false) {
  return {
    categoryAxis: [{ properties: { show: bool(true), fontSize: num(10), labelColor: color(C.muted), showAxisTitle: bool(false), gridlineShow: bool(false), innerPadding: num(28), fontFamily: str(FONT.text) } }],
    valueAxis: [{ properties: { show: bool(showValueAxis), fontSize: num(10), labelColor: color(C.muted), showAxisTitle: bool(false), gridlineShow: bool(showValueAxis), gridlineColor: color(C.line), labelDisplayUnits: num(1000000) } }],
  };
}
function legendObj(show) {
  return { legend: [{ properties: { show: bool(show), position: str('TopRight'), fontSize: num(10), labelColor: color(C.muted) } }] };
}

// generic cartesian chart
function cartesian(pageKey, id, pos, type, title, { category, y, colors, sort, filters, labels = true, valueAxis = false, legend, alt, names = {}, labelUnits = 0, dp, dashed = [] }) {
  const ys = Array.isArray(y) ? y : [y];
  const objects = { ...axisObjs(valueAxis), ...legendObj(legend ?? ys.length > 1) };
  objects.labels = [{ properties: { show: bool(labels), fontSize: num(10), color: color(C.ink), labelDisplayUnits: num(labelUnits), ...(dp !== undefined ? { labelPrecision: int(dp) } : {}) } }];
  if (ys.length > 1) objects.dataPoint = seriesColors(ys, colors);
  else objects.dataPoint = [{ properties: { defaultColor: color(colors[0]) } }];
  if (type === 'lineChart' || type === 'areaChart') {
    objects.lineStyles = [{ properties: { strokeWidth: num(3), showMarker: bool(false), lineChartType: str('smooth'), interpolationSmooth: str('monotoneX') } }];
    dashed.forEach((r) => { const f = F(r); objects.lineStyles.push({ properties: { lineStyle: str('dashed'), strokeWidth: num(2) }, selector: { metadata: `${f.table}.${f.name}` } }); });
    delete objects.categoryAxis[0].properties.innerPadding;
  }
  if (type === 'areaChart') objects.dataPoint.forEach((d) => { d.properties.transparency = num(78); });
  const query = { queryState: { Category: { projections: [proj(category)] }, Y: { projections: ys.map((r) => proj(r, names[r])) } } };
  if (sort) query.sortDefinition = { sort: [{ field: F(sort.by).field, direction: sort.dir }], isDefaultSort: false };
  const body = { visualType: type, query, objects, visualContainerObjects: chrome(title) };
  if (alt) body.visualContainerObjects.general = [{ properties: { altText: str(alt) } }];
  return visual(pageKey, id, pos, body, { filters });
}

function donut(pageKey, id, pos, title, { category, y, scopeColors, alt }) {
  const objects = {
    legend: [{ properties: { show: bool(true), position: str('RightCenter'), fontSize: num(10), labelColor: color(C.ink) } }],
    labels: [{ properties: { show: bool(true), labelStyle: str('Percent of total'), fontSize: num(10), color: color(C.ink), labelPrecision: int(0), percentageLabelPrecision: int(0) } }],
    slices: [{ properties: { innerRadiusRatio: int(68) } }],
  };
  if (scopeColors) {
    const f = F(category);
    objects.dataPoint = Object.entries(scopeColors).map(([val, clr]) => ({
      properties: { fill: color(clr) },
      selector: { data: [{ scopeId: { Comparison: { ComparisonKind: 0, Left: f.field, Right: { Literal: { Value: `'${val}'` } } } } }] },
    }));
  }
  const body = {
    visualType: 'donutChart',
    query: {
      queryState: { Category: { projections: [proj(category)] }, Y: { projections: [proj(y)] } },
      sortDefinition: { sort: [{ field: F(y).field, direction: 'Descending' }], isDefaultSort: false },
    },
    objects,
    visualContainerObjects: chrome(title),
  };
  if (alt) body.visualContainerObjects.general = [{ properties: { altText: str(alt) } }];
  return visual(pageKey, id, pos, body);
}

function table(pageKey, id, pos, title, refs, { sort, filters, names = {}, alt } = {}) {
  const query = { queryState: { Values: { projections: refs.map((r) => proj(r, names[r])) } } };
  if (sort) query.sortDefinition = { sort: [{ field: F(sort.by).field, direction: sort.dir }], isDefaultSort: false };
  const body = {
    visualType: 'tableEx',
    query,
    objects: {
      columnHeaders: [{ properties: {
        columnAdjustment: str('growToFit'), autoSizeColumnWidth: bool(true),
        fontColor: color(C.muted), backColor: color(C.card), fontSize: num(10), bold: bool(true),
      } }],
      values: [{ properties: {
        fontSize: num(10), fontColorPrimary: color(C.ink), fontColorSecondary: color(C.ink),
        backColorPrimary: color(C.card), backColorSecondary: color('#FAFAFB'),
      } }],
      grid: [{ properties: { gridHorizontal: bool(true), gridHorizontalColor: color(C.line), gridVertical: bool(false), rowPadding: num(4) } }],
      total: [{ properties: { totals: bool(false) } }],
    },
    visualContainerObjects: { ...chrome(title), stylePreset: [{ properties: { name: str('None') } }] },
  };
  if (alt) body.visualContainerObjects.general = [{ properties: { altText: str(alt) } }];
  return visual(pageKey, id, pos, body, { filters });
}

// green when >= 0, red when < 0, on matrix/table cells
function signColorRule(ref) {
  const f = F(ref);
  const cmp = (kind, clr) => ({ Condition: { Comparison: { ComparisonKind: kind, Left: f.field, Right: { Literal: { Value: '0D' } } } }, Value: { Literal: { Value: `'${clr}'` } } });
  return {
    properties: { fontColor: { solid: { color: { expr: { Conditional: { Cases: [cmp(2, C.green), cmp(3, C.red)] } } } } } },
    selector: { data: [{ dataViewWildcard: { matchingOption: 1 } }], metadata: `${f.table}.${f.name}` },
  };
}
function matrix(pageKey, id, pos, title, { rows, columns, values, alt, signColor }) {
  const body = {
    visualType: 'pivotTable',
    query: { queryState: {
      Rows: { projections: [proj(rows)] },
      Columns: { projections: [proj(columns)] },
      Values: { projections: [proj(values)] },
    } },
    objects: {
      columnHeaders: [{ properties: {
        columnAdjustment: str('growToFit'), autoSizeColumnWidth: bool(true),
        fontColor: color(C.muted), backColor: color(C.card), fontSize: num(10), bold: bool(true),
      } }],
      rowHeaders: [{ properties: { fontColor: color(C.ink), fontSize: num(10), backColor: color(C.card) } }],
      values: [{ properties: {
        fontSize: num(11), fontColorPrimary: color(C.ink), fontColorSecondary: color(C.ink),
        backColorPrimary: color(C.card), backColorSecondary: color(C.card),
      } }, ...(signColor ? [signColorRule(values)] : [])],
      grid: [{ properties: { gridHorizontal: bool(true), gridHorizontalColor: color(C.line), gridVertical: bool(false), rowPadding: num(3) } }],
    },
    visualContainerObjects: { ...chrome(title), stylePreset: [{ properties: { name: str('None') } }] },
  };
  if (alt) body.visualContainerObjects.general = [{ properties: { altText: str(alt) } }];
  return visual(pageKey, id, pos, body);
}

function shapeRect(pageKey, id, pos, fill, radius = 16) {
  return visual(pageKey, id, pos, {
    visualType: 'shape',
    objects: {
      shape: [{ properties: { tileShape: str('rectangleRounded'), rectangleRoundedCurve: int(radius) }, selector: { id: 'default' } }],
      fill: [{ properties: { show: bool(false), fillColor: color(fill), transparency: num(100) }, selector: { id: 'default' } }],
      outline: [
        { properties: { show: bool(false) } },
        { properties: { show: bool(false), weight: num(0), lineColor: color(fill), transparency: num(100) }, selector: { id: 'default' } },
      ],
    },
    visualContainerObjects: {
      background: [{ properties: { show: bool(true), color: color(fill), transparency: num(0) } }],
      border: [{ properties: { show: bool(true), color: color(fill === C.card ? C.line : fill), radius: num(radius), width: num(1) } }],
      dropShadow: [{ properties: { show: bool(fill !== C.card), preset: str('Bottom'), position: str('Outer'), color: color('#1E2329'), transparency: num(90), shadowBlur: num(14), shadowDistance: num(3), shadowSpread: num(0) } }],
      padding: [{ properties: { top: num(0), bottom: num(0), left: num(0), right: num(0) } }],
      visualHeader: [{ properties: { show: bool(false) } }],
      title: [{ properties: { show: bool(false) } }],
    },
  }, { z: 500, howCreated: 'InsertVisualButton' });
}

function navButton(pageKey, id, pos, label, targetPageName, active) {
  const txt = active ? '#FFFFFF' : '#374151';
  return visual(pageKey, id, pos, {
    visualType: 'actionButton',
    objects: {
      text: [
        { properties: { show: bool(true) } },
        { properties: { text: str(label), fontSize: num(12), fontColor: color(txt), horizontalAlignment: str('left'), fontFamily: str(active ? 'Segoe UI Semibold' : 'Segoe UI'), leftMargin: num(16) }, selector: { id: 'default' } },
      ],
      icon: [{ properties: { show: bool(false) } }],
      fill: [
        { properties: { show: bool(active) } },
        { properties: { fillColor: color(active ? C.ink : '#F3F4F6'), transparency: num(0) }, selector: { id: 'default' } },
        { properties: { fillColor: color(active ? C.ink : '#F3F4F6'), transparency: num(0) }, selector: { id: 'hover' } },
      ],
      outline: [{ properties: { show: bool(false) } }],
      shape: [
        { properties: { tileShape: str('rectangleRounded'), roundEdge: int(10) } },
        { properties: { tileShape: str('rectangleRounded') }, selector: { id: 'default' } },
      ],
    },
    visualContainerObjects: {
      background: [{ properties: { show: bool(false) } }],
      border: [{ properties: { show: bool(false) } }],
      padding: [{ properties: { top: num(0), bottom: num(0), left: num(0), right: num(0) } }],
      title: [{ properties: { show: bool(false) } }],
      visualLink: [{ properties: { show: bool(true), type: str('PageNavigation'), navigationSection: str(targetPageName), tooltip: str(`Go to ${label}`) } }],
    },
    drillFilterOtherVisuals: true,
  }, { howCreated: 'InsertVisualButton' });
}

// --- pages
const PAGES = [
  { key: 'overview', display: 'Executive Overview' },
  { key: 'sales', display: 'Sales & Budget' },
  { key: 'receivables', display: 'Receivables & Credit' },
  { key: 'stock', display: 'Inventory Health' },
  { key: 'forecast', display: 'Forecast & Action List' },
];
PAGES.forEach((p) => { p.name = hex20('page/' + p.key); });

function sidebar(page) {
  const out = [];
  const rail = rect([1, 1, 3, 13]);
  out.push(shapeRect(page.key, 'nav_bg', rail, C.card, 20));
  out.push(textbox(page.key, 'brand_logo', { x: rail.x + 24, y: rail.y + 24, width: rail.width - 48, height: 64 }, [
    { textRuns: [run('Qamar ', 24, C.ink, FONT.display), run('MIS', 24, C.orange, FONT.display)], horizontalTextAlignment: 'left' },
    { textRuns: [run('Monthly management pack', 11, C.muted)], horizontalTextAlignment: 'left' },
  ]));
  out.push(textbox(page.key, 'nav_section', { x: rail.x + 24, y: rail.y + 112, width: rail.width - 48, height: 24 }, [
    { textRuns: [run('REPORTS', 11, C.grey, 'Segoe UI Semibold')], horizontalTextAlignment: 'left' },
  ]));
  PAGES.forEach((t, i) => {
    out.push(navButton(page.key, 'nav_' + t.key, { x: rail.x + 16, y: rail.y + 144 + i * 56, width: rail.width - 32, height: 48 }, t.display, t.name, t.key === page.key));
  });
  out.push(textbox(page.key, 'nav_footer', { x: rail.x + 24, y: rail.y + rail.height - 72, width: rail.width - 48, height: 48 }, [
    { textRuns: [run('Prepared by Finance & MIS', 11, C.muted)], horizontalTextAlignment: 'left' },
    { textRuns: [run('Refreshed 30-Nov-2026  ·  Simulated data', 11, C.muted)], horizontalTextAlignment: 'left' },
  ]));
  return out;
}

function headerBand(page, title, slicers) {
  const out = [header(page.key, rect([3, 1, 10, 2]), title)];
  const fr = rect([10, 1, 13, 2]);
  slicers.forEach(([ref, label, selected], i) => {
    const s = slot(fr, i + 1, slicers.length, 'h');
    out.push(slicer(page.key, 'slicer_' + i, { ...s, height: 80, y: fr.y }, ref, label, selected));
  });
  return out;
}

function kpiStrip(page, region, items) {
  const r = rect(region);
  return items.map(([ref, label, opts], i) => card(page.key, 'kpi_' + i, slot(r, i + 1, items.length, 'h'), ref, label, opts || {}));
}

const AMT = { dp: 1 };          // AED amounts: 88.2M, not 88M
const CNT = { units: 1, dp: 0 }; // counts: 1,024, not 1K
const BUILD = {
  overview(p) {
    const v = [...sidebar(p), ...headerBand(p, 'Executive Overview', [['Date[Year Month]', 'Month', 'Nov 2026'], ['Branch[Branch]', 'Branch']])];
    v.push(...kpiStrip(p, [3, 2, 10, 4], [
      ['Sales[Sales]', 'Net Sales (AED)', { accent: C.orange, ...AMT }],
      ['Sales[Sales vs LY (%)]', 'Vs Last Year', { accent: C.green }],
      ['Budget[Budget Achievement (%)]', 'Vs Budget', { accent: C.ink }],
      ['Collections[Collections]', 'Collected (AED)', { accent: C.green, ...AMT }],
      ['Invoices[E-Invoice Ready (%)]', 'E-Invoice Ready', { accent: C.ink }],
    ]));
    // dark composite AR panel
    const ar = rect([10, 2, 13, 7]);
    v.push(shapeRect(p.key, 'ar_bg', ar, C.ink, 18));
    v.push(textbox(p.key, 'ar_title', { x: ar.x + 24, y: ar.y + 20, width: ar.width - 48, height: 28 }, [
      { textRuns: [run('Receivables Snapshot', 15, '#FFFFFF', FONT.display)], horizontalTextAlignment: 'left' },
    ]));
    const inner = { x: ar.x + 12, y: ar.y + 52, width: ar.width - 24, height: ar.height - 64 };
    v.push(card(p.key, 'ar_open', { x: inner.x, y: inner.y, width: inner.width, height: 96 }, 'Invoices[Open AR]', 'Total Open AR (AED)', { dark: true, transparent: true, valueSize: 32, ...AMT }));
    const third = (inner.height - 96 - 16) / 3;
    [['Invoices[AR 90+]', 'Over 90 Days (AED)', C.orange, AMT], ['Invoices[AR 90+ (%)]', '% Over 90 Days', C.orange, {}], ['Invoices[Customers Over Credit Limit]', 'Customers Over Limit', '#FFFFFF', CNT]].forEach(([ref, label, clr, fmt], i) => {
      v.push(card(p.key, 'ar_' + i, { x: inner.x, y: snap(inner.y + 104 + i * (third + 4)), width: inner.width, height: snap(third) }, ref, label, { dark: true, transparent: true, valueSize: 20, labelSize: 11, valueColor: clr, ...fmt }));
    });
    v.push(donut(p.key, 'sales_by_category', rect([3, 4, 6, 8]), 'Sales Mix by Category', { category: 'Category[Category]', y: 'Sales[Sales]', alt: 'Donut chart of net sales share by product category' }));
    v.push(cartesian(p.key, 'branch_vs_ly', rect([6, 4, 10, 8]), 'clusteredColumnChart', 'Branch Sales: This Year vs Last Year', {
      category: 'Branch[Branch]', y: ['Sales[Sales]', 'Sales[Sales (LY)]'], colors: [C.orange, C.green], sort: { by: 'Sales[Sales]', dir: 'Descending' },
      names: { 'Sales[Sales]': 'This year', 'Sales[Sales (LY)]': 'Last year' }, dp: 1,
      alt: 'Clustered columns comparing net sales with the same period last year for each branch',
    }));
    v.push(cartesian(p.key, 'sales_trend', rect([3, 8, 10, 13]), 'lineChart', 'Monthly Sales vs Budget (AED)', {
      category: 'Date[Year Month]', y: ['Sales[Sales]', 'Budget[Budget]'], colors: [C.orange, C.ink], labels: false, valueAxis: true,
      names: { 'Sales[Sales]': 'Actual', 'Budget[Budget]': 'Budget' }, dashed: ['Budget[Budget]'],
      filters: [TREND_FILTER('overview_trend')], alt: 'Line chart of monthly net sales against a dashed budget line, Jun 2025 to Nov 2026',
    }));
    v.push(cartesian(p.key, 'top_customers', rect([10, 7, 13, 13]), 'barChart', 'Top 5 Customers', {
      category: 'Customer[Customer]', y: 'Sales[Sales]', colors: [C.orange], sort: { by: 'Sales[Sales]', dir: 'Descending' }, dp: 2,
      filters: [fTopN('overview_top5', 'Customer[Customer]', 'Sales[Sales]', 5)], alt: 'Bar chart ranking the five customers with the highest net sales',
    }));
    // AR is a balance at 30-Nov, so the month slicer must not cut it to one month's invoices
    p.interactions = [['slicer_0', 'sales_trend'], ...['ar_open', 'ar_0', 'ar_1', 'ar_2'].map((t) => ['slicer_0', t])];
    return v;
  },
  sales(p) {
    const v = [...sidebar(p), ...headerBand(p, 'Sales & Budget', [['Date[Year Month]', 'Month', 'Nov 2026'], ['Branch[Branch]', 'Branch']])];
    v.push(...kpiStrip(p, [3, 2, 13, 4], [
      ['Sales[Sales]', 'Net Sales (AED)', { accent: C.orange, ...AMT }],
      ['Budget[Budget Variance (%)]', 'Variance to Budget', { accent: C.ink }],
      ['Sales[Sales vs LY (%)]', 'Vs Last Year', { accent: C.green }],
      ['Sales[Gross Margin (%)]', 'Gross Margin', { accent: C.ink }],
      ['Salesman Performance[Commission]', 'Commission Payable (AED)', { accent: C.green, dp: 0 }],
    ]));
    v.push(cartesian(p.key, 'sales_vs_budget', rect([3, 4, 8, 8]), 'clusteredColumnChart', 'Actual vs Budget by Month (AED)', {
      category: 'Date[Year Month]', y: ['Sales[Sales]', 'Budget[Budget]'], colors: [C.orange, C.ink], labels: false, valueAxis: true,
      names: { 'Sales[Sales]': 'Actual', 'Budget[Budget]': 'Budget' },
      filters: [TREND_FILTER('sales_trend')], alt: 'Clustered columns of monthly net sales and budget',
    }));
    v.push(matrix(p.key, 'variance_matrix', rect([8, 4, 13, 8]), 'Budget Variance by Category and Branch', {
      rows: 'Category[Category]', columns: 'Branch[Branch]', values: 'Budget[Budget Variance (%)]', signColor: true,
      alt: 'Matrix of budget variance percent by category and branch, green above budget and red below',
    }));
    v.push(cartesian(p.key, 'salesman_achievement', rect([3, 8, 7, 13]), 'barChart', 'Collection Target Achievement', {
      category: 'Salesman[Salesman]', y: 'Salesman Performance[Target Achievement (%)]', colors: [C.green], sort: { by: 'Salesman Performance[Target Achievement (%)]', dir: 'Descending' },
      labelUnits: 1, alt: 'Bar chart of each salesman collection target achievement percent',
    }));
    v.push(table(p.key, 'salesman_detail', rect([7, 8, 13, 13]), 'Salesman Scorecard', [
      'Salesman[Salesman]', 'Salesman[Home Branch]', 'Sales[Sales]', 'Salesman Performance[Collected (Net)]',
      'Salesman Performance[Collection Target]', 'Salesman Performance[Target Achievement (%)]', 'Salesman Performance[Commission]',
    ], { sort: { by: 'Salesman Performance[Commission]', dir: 'Descending' }, names: { 'Salesman[Home Branch]': 'Branch', 'Sales[Sales]': 'Sales', 'Salesman Performance[Collected (Net)]': 'Collected', 'Salesman Performance[Collection Target]': 'Target', 'Salesman Performance[Target Achievement (%)]': 'Achieved %' } }));
    p.interactions = [['slicer_0', 'sales_vs_budget']];
    return v;
  },
  receivables(p) {
    const v = [...sidebar(p), ...headerBand(p, 'Receivables & Credit Control', [['Branch[Branch]', 'Branch'], ['Salesman[Salesman]', 'Salesman']])];
    v.push(...kpiStrip(p, [3, 2, 13, 4], [
      ['Invoices[Open AR]', 'Open AR (AED)', { accent: C.ink, ...AMT }],
      ['Invoices[Overdue AR (%)]', '% Overdue', { accent: C.orange }],
      ['Invoices[AR 90+]', 'Over 90 Days (AED)', { accent: C.orange, valueColor: C.orange, ...AMT }],
      ['Invoices[Customers Over Credit Limit]', 'Customers Over Limit', { accent: C.red, ...CNT }],
      ['PDC[Returned Cheques]', 'Returned Cheques', { accent: C.red, ...CNT }],
    ]));
    v.push(cartesian(p.key, 'aging_columns', rect([3, 4, 7, 8]), 'columnChart', 'AR Aging (AED)', {
      category: 'Invoices[Aging Bucket]', y: 'Invoices[Open AR]', colors: [C.ink], sort: { by: 'Invoices[Aging Bucket]', dir: 'Ascending' }, dp: 1,
      filters: [fCompare('rec_aging_notpaid', 'Invoices[Aging Bucket]', 'In', ['Paid'], true)], alt: 'Column chart of open receivables by days past due',
    }));
    v.push(cartesian(p.key, 'collections_trend', rect([7, 4, 13, 8]), 'lineChart', 'Invoiced vs Collected by Month (AED)', {
      category: 'Date[Year Month]', y: ['Collections[Collections]', 'Sales[Sales]'], colors: [C.green, C.orange], labels: false, valueAxis: true,
      names: { 'Collections[Collections]': 'Collected', 'Sales[Sales]': 'Invoiced' },
      filters: [TREND_FILTER('rec_trend')], alt: 'Line chart of monthly cash collected against net sales',
    }));
    v.push(table(p.key, 'customer_ar', rect([3, 8, 9, 13]), 'Customer Balances', [
      'Customer[Customer]', 'Customer[Emirate]', 'Customer[Account Salesman]', 'Customer[Credit Limit]',
      'Invoices[Open AR]', 'Invoices[AR 90+]', 'Invoices[Overdue AR (%)]',
    ], { sort: { by: 'Invoices[Open AR]', dir: 'Descending' }, names: { 'Customer[Account Salesman]': 'Salesman', 'Invoices[AR 90+]': '90+ Days', 'Invoices[Overdue AR (%)]': '% Overdue' } }));
    v.push(table(p.key, 'returned_cheques', rect([9, 8, 13, 13]), 'Bounced Cheques – Follow Up', [
      'PDC[Cheque Date]', 'PDC[Customer Name]', 'PDC[Cheque No]', 'PDC[PDC Amount]',
    ], { sort: { by: 'PDC[PDC Amount]', dir: 'Descending' }, filters: [fCompare('rec_returned', 'PDC[PDC Status]', 'In', ['Returned'])], names: { 'PDC[Cheque Date]': 'Date', 'PDC[Customer Name]': 'Customer', 'PDC[Cheque No]': 'Cheque #', 'PDC[PDC Amount]': 'Amount' } }));
    return v;
  },
  stock(p) {
    const v = [...sidebar(p), ...headerBand(p, 'Inventory Health', [['Branch[Branch]', 'Branch'], ['Category[Category]', 'Category']])];
    v.push(...kpiStrip(p, [3, 2, 13, 4], [
      ['Stock[Stock Value]', 'Stock at Cost (AED)', { accent: C.ink, ...AMT }],
      ['Stock[Dead Stock Value]', 'Dead Stock (AED)', { accent: C.orange, valueColor: C.orange, ...AMT }],
      ['Stock[Dead and Slow Stock (%)]', 'Dead + Slow %', { accent: C.orange }],
      ['Stock[Reorder Now Lines]', 'Lines to Reorder', { accent: C.ink, ...CNT }],
      ['Stock[Negative Stock Lines]', 'Negative Stock Lines', { accent: C.red, ...CNT }],
    ]));
    v.push(donut(p.key, 'status_donut', rect([3, 4, 6, 8]), 'Stock Value by Status', {
      category: 'Stock[Stock Status]', y: 'Stock[Stock Value]',
      scopeColors: { 'Healthy': C.green, 'Reorder now': C.ink, 'Slow moving': C.peach, 'Dead stock': C.orange, 'Negative stock - check postings': C.red },
      alt: 'Donut chart of stock value split by health status',
    }));
    v.push(cartesian(p.key, 'category_bars', rect([6, 4, 10, 8]), 'barChart', 'Stock Value by Category (AED)', {
      category: 'Category[Category]', y: 'Stock[Stock Value]', colors: [C.ink], sort: { by: 'Stock[Stock Value]', dir: 'Descending' }, dp: 1,
      alt: 'Bar chart of stock value by product category',
    }));
    v.push(cartesian(p.key, 'branch_columns', rect([10, 4, 13, 8]), 'columnChart', 'Stock Value by Branch (AED)', {
      category: 'Branch[Branch]', y: 'Stock[Stock Value]', colors: [C.ink], sort: { by: 'Stock[Stock Value]', dir: 'Descending' }, dp: 1,
      alt: 'Column chart of stock value by branch',
    }));
    v.push(table(p.key, 'stock_action_list', rect([3, 8, 13, 13]), 'Stock Lines to Action', [
      'Product[SKU]', 'Product[Product]', 'Branch[Branch]', 'Stock[Stock Status]', 'Stock[Qty On Hand]', 'Stock[Stock Value]',
      'Stock[Days of Cover]', 'Product[Lead Time Days]', 'Stock[Days Since Last Sale]',
    ], { sort: { by: 'Stock[Stock Value]', dir: 'Descending' }, filters: [fCompare('stock_not_healthy', 'Stock[Stock Status]', 'In', ['Healthy'], true)], names: { 'Stock[Stock Status]': 'Status', 'Stock[Qty On Hand]': 'Qty', 'Product[Lead Time Days]': 'Lead Time (d)', 'Stock[Days Since Last Sale]': 'Days Since Sale' } }));
    return v;
  },
  forecast(p) {
    const v = [...sidebar(p), ...headerBand(p, 'Forecast & Action List', [['Branch[Branch]', 'Branch'], ['Exceptions[Area]', 'Area']])];
    v.push(...kpiStrip(p, [3, 2, 13, 4], [
      ['Forecast[Forecast Sales]', 'Forecast Dec–Feb (AED)', { accent: C.orange, ...AMT }],
      ['Forecast[Forecast MAPE (%)]', 'Forecast Error (MAPE)', { accent: C.ink }],
      ['Exceptions[Exception Count]', 'Open Exceptions', { accent: C.orange, ...CNT }],
      ['Invoices[Not Ready Invoices]', 'Invoices Not E-Invoice Ready', { accent: C.red, ...CNT }],
    ]));
    v.push(cartesian(p.key, 'forecast_line', rect([3, 4, 9, 9]), 'lineChart', 'Actual vs Forecast Sales (AED)', {
      category: 'Date[Year Month]', y: ['Forecast[Forecast Actual Sales]', 'Forecast[Forecast Sales]'], colors: [C.ink, C.orange], labels: false, valueAxis: true,
      names: { 'Forecast[Forecast Actual Sales]': 'Actual', 'Forecast[Forecast Sales]': 'Forecast' }, dashed: ['Forecast[Forecast Sales]'],
      filters: [fBetween('fc_range', 'Date[Year Month Key]', 202506, 202702)], alt: 'Line chart of monthly actual sales through Nov 2026 and dashed forecast sales Dec 2026 to Feb 2027',
    }));
    v.push(table(p.key, 'model_table', rect([9, 4, 13, 9]), 'Forecast Method by Branch', [
      'Branch[Branch]', 'Forecast[Model]', 'Forecast[Forecast MAPE (%)]', 'Forecast[Forecast Sales]',
    ], { filters: [fCompare('fc_series', 'Forecast[Series]', 'In', ['Forecast'])], names: { 'Forecast[Model]': 'Method', 'Forecast[Forecast MAPE (%)]': 'MAPE', 'Forecast[Forecast Sales]': 'Forecast' } }));
    v.push(cartesian(p.key, 'exceptions_by_type', rect([3, 9, 7, 13]), 'barChart', 'Open Exceptions by Type', {
      category: 'Exceptions[Exception Type]', y: 'Exceptions[Exception Count]', colors: [C.orange], sort: { by: 'Exceptions[Exception Count]', dir: 'Descending' },
      labelUnits: 1, alt: 'Bar chart of open exceptions by type',
    }));
    v.push(table(p.key, 'exceptions_detail', rect([7, 9, 13, 13]), 'Finance Action List', [
      'Exceptions[Event Date]', 'Exceptions[Exception Type]', 'Exceptions[Reference]', 'Customer[Customer]', 'Exceptions[Exception Amount]',
    ], { sort: { by: 'Exceptions[Exception Amount]', dir: 'Descending' }, names: { 'Exceptions[Event Date]': 'Date', 'Exceptions[Exception Type]': 'Issue', 'Exceptions[Exception Amount]': 'Amount' } }));
    return v;
  },
};

// --- theme
function writeTheme() {
  const theme = {
    name: THEME_FILE,
    dataColors: [C.ink, C.orange, C.green, C.grey, C.peach, C.mint, '#4B5563', '#FBD5BC'],
    background: C.card, foreground: C.ink, tableAccent: C.orange,
    good: C.green, neutral: '#D9B300', bad: C.red,
    textClasses: {
      callout: { fontSize: 30, fontFace: FONT.display, color: C.ink },
      title: { fontSize: 14, fontFace: FONT.display, color: C.ink },
      header: { fontSize: 12, fontFace: 'Segoe UI Semibold', color: C.ink },
      label: { fontSize: 10, fontFace: 'Segoe UI', color: C.muted },
    },
    visualStyles: {
      '*': { '*': {
        border: [{ show: true, color: { solid: { color: C.line } }, radius: 18 }],
        dropShadow: [{ show: false }],
        subTitle: [{ show: false }],
        padding: [{ top: 12, bottom: 12, left: 14, right: 14 }],
        categoryAxis: [{ gridlineShow: false }],
        valueAxis: [{ gridlineStyle: 'dotted', gridlineColor: { solid: { color: C.line } } }],
      } },
      page: { '*': {
        background: [{ color: { solid: { color: C.canvas } }, transparency: 0 }],
        outspace: [{ color: { solid: { color: C.canvas } }, transparency: 0 }],
      } },
    },
  };
  const dir = path.join(REPORT, 'StaticResources', 'RegisteredResources');
  fs.mkdirSync(dir, { recursive: true });
  for (const f of fs.readdirSync(dir)) if (f.startsWith(THEME_NAME)) fs.unlinkSync(path.join(dir, f));
  fs.writeFileSync(path.join(dir, THEME_FILE), JSON.stringify(theme, null, 2));

  const rp = path.join(DEF, 'report.json');
  const report = JSON.parse(fs.readFileSync(rp, 'utf8'));
  const base = report.themeCollection.baseTheme;
  report.themeCollection.customTheme = { name: THEME_FILE, reportVersionAtImport: base.reportVersionAtImport, type: 'RegisteredResources' };
  report.resourcePackages = report.resourcePackages.filter((r) => r.type !== 'RegisteredResources');
  report.resourcePackages.push({ name: 'RegisteredResources', type: 'RegisteredResources', items: [{ name: THEME_FILE, path: THEME_FILE, type: 'CustomTheme' }] });
  fs.writeFileSync(rp, JSON.stringify(report, null, 2));
}

// --- write
function main() {
  loadMeasures();
  writeTheme();
  fs.rmSync(PAGES_DIR, { recursive: true, force: true });
  fs.mkdirSync(PAGES_DIR, { recursive: true });
  for (const p of PAGES) {
    Z = 1000;
    const dir = path.join(PAGES_DIR, p.name);
    fs.mkdirSync(path.join(dir, 'visuals'), { recursive: true });
    const visuals = BUILD[p.key](p);
    const pageJson = {
      $schema: SCHEMA.page, name: p.name, displayName: p.display, displayOption: 'FitToPage', height: CANVAS.h, width: CANVAS.w,
      objects: {
        background: [{ properties: { color: color(C.canvas), transparency: num(0) } }],
        outspace: [{ properties: { color: color(C.canvas), transparency: num(0) } }],
      },
    };
    if (p.interactions) pageJson.visualInteractions = p.interactions.map(([src, tgt]) => ({ source: hex20(p.key + '/' + src), target: hex20(p.key + '/' + tgt), type: 'NoFilter' }));
    fs.writeFileSync(path.join(dir, 'page.json'), JSON.stringify(pageJson, null, 2));
    const seen = new Set();
    for (const v of visuals) {
      if (seen.has(v.name)) throw new Error('duplicate visual id on ' + p.key);
      seen.add(v.name);
      fs.mkdirSync(path.join(dir, 'visuals', v.name), { recursive: true });
      fs.writeFileSync(path.join(dir, 'visuals', v.name, 'visual.json'), JSON.stringify(v, null, 2));
    }
    console.log(`${p.display}: ${visuals.length} visuals`);
  }
  fs.writeFileSync(path.join(PAGES_DIR, 'pages.json'), JSON.stringify({
    $schema: SCHEMA.pages, pageOrder: PAGES.map((p) => p.name), activePageName: PAGES[0].name,
  }, null, 2));
}
main();
