// 由 delivery/data/gbm_struct_model.json 生成, 勿手改. 千板版 train462, test231 AUC 0.851
const MODEL={"features":["cut19_cross_per_mm_max","cut19_frac_over08","cut19_ratio_max","cut19_ratio_mean","cut19_ratio_p90","cut19_ratio_std","cut19_top2_mean","devdens_p95","devdens_p99","devdens_peak","devdens_smooth_peak","pin_edge_frac_lt05","pin_edge_frac_lt2","pin_in_overflow_frac","pin_nn_frac_lt0.3","pin_nn_frac_lt0.5","pin_nn_frac_lt0.8","pin_nn_frac_lt1.27","pin_nn_p25","pin_rudy_at_pin_p90","pindens_p95","pindens_p99","pindens_peak","pindens_smooth_peak","pinrudy_p50","pinrudy_p75","pinrudy_p90","pinrudy_p95","pinrudy_p99","pinrudy_peak","pinrudy_top1pct_mean","rudy_over_0.5cap_frac","rudy_over_0.8cap_frac","rudy_over_1.0cap_frac","rudy_over_1.5cap_frac","rudy_overflow_frac_pos","rudy_overflow_p95","rudy_p50","rudy_p75","rudy_p90","rudy_p95","rudy_p99","rudy_peak","rudy_top1pct_mean"],"log_features":["cut19_cross_per_mm_max","devdens_peak","devdens_smooth_peak","pin_rudy_at_pin_p90","pindens_peak","pindens_smooth_peak","pinrudy_p50","pinrudy_p75","pinrudy_p90","pinrudy_p95","pinrudy_p99","pinrudy_peak","pinrudy_top1pct_mean","rudy_over_0.5cap_frac","rudy_over_0.8cap_frac","rudy_over_1.0cap_frac","rudy_over_1.5cap_frac","rudy_overflow_frac_pos","rudy_overflow_p95","rudy_p50","rudy_p75","rudy_p90","rudy_p95","rudy_p99","rudy_peak","rudy_top1pct_mean"],"init":0.04329671913282874,"lr":0.1,"stumps":[{"j":0,"thr":0.3005960593496595,"lv":0.9202015613589278,"rv":-0.9520695818043707},{"j":40,"thr":0.8408638396945352,"lv":0.6379314839583419,"rv":-1.1871862880469215},{"j":23,"thr":0.1582923456198289,"lv":1.034092076706296,"rv":-0.6707117610428459},{"j":23,"thr":0.22636102119918877,"lv":0.6294756222680814,"rv":-0.9725799238341525},{"j":40,"thr":0.8408638396945352,"lv":0.5564130344416202,"rv":-1.037563472698878},{"j":21,"thr":0.28125,"lv":0.3743035865894818,"rv":-1.4071644061915192},{"j":0,"thr":0.3005960593496595,"lv":0.688106674904697,"rv":-0.7121940542633051},{"j":23,"thr":0.2805457316348789,"lv":0.39226695140012,"rv":-1.108671514408609},{"j":38,"thr":0.23931258162712843,"lv":0.8315221722783925,"rv":-0.5088526990923746},{"j":39,"thr":0.750314907930665,"lv":0.3624016138925485,"rv":-1.0713580190240404},{"j":23,"thr":0.1582923456198289,"lv":0.7611585373433216,"rv":-0.49036065274897195},{"j":21,"thr":0.28125,"lv":0.2937240499332816,"rv":-1.161491421829759},{"j":37,"thr":0.07601581737109342,"lv":0.5879178984046852,"rv":-0.5634663893302793},{"j":40,"thr":0.8408638396945352,"lv":0.4040254007938853,"rv":-0.7815523613481451},{"j":22,"thr":0.4258761053682919,"lv":0.3084841576615348,"rv":-0.9254337092146239},{"j":38,"thr":0.39138450961272964,"lv":0.3518580544061613,"rv":-0.7767720814991862},{"j":23,"thr":0.1582923456198289,"lv":0.6282616607146833,"rv":-0.40314191470398103},{"j":39,"thr":0.750314907930665,"lv":0.2738183562676064,"rv":-0.8676703418044303},{"j":21,"thr":0.28125,"lv":0.2345833582479821,"rv":-1.0033178258527153},{"j":37,"thr":0.07601581737109342,"lv":0.47684787509496585,"rv":-0.4634773524293764},{"j":40,"thr":0.8408638396945352,"lv":0.315287070299148,"rv":-0.6387237881352454},{"j":22,"thr":0.4258761053682919,"lv":0.25460719693964706,"rv":-0.7998403332216059},{"j":38,"thr":0.23304094478317455,"lv":0.5784078019264275,"rv":-0.3289374149037906},{"j":42,"thr":1.652821666873863,"lv":0.21693175985692398,"rv":-0.8272240829499216},{"j":21,"thr":0.28125,"lv":0.19339907468351952,"rv":-0.8919543253947277},{"j":21,"thr":0.2243750000000091,"lv":0.617912369950739,"rv":-0.2746273855969889},{"j":4,"thr":0.06020264241650627,"lv":0.36528151635142225,"rv":-0.44067439687809984},{"j":23,"thr":0.349569623878059,"lv":0.16178700333710527,"rv":-0.9040345570291652},{"j":31,"thr":0.022570500212265428,"lv":0.1595465950525582,"rv":-0.8929746850720797},{"j":3,"thr":0.04674544135549413,"lv":0.19228457558548295,"rv":-0.7092719090280831},{"j":22,"thr":0.4258761053682919,"lv":0.20024682459957388,"rv":-0.6679385867711295},{"j":42,"thr":1.652821666873863,"lv":0.17755744704307794,"rv":-0.7233316962590829},{"j":37,"thr":0.073226080180579,"lv":0.3698377868322252,"rv":-0.34412684401315885},{"j":23,"thr":0.09982521861922661,"lv":0.6959671173158375,"rv":-0.17585003775610142},{"j":31,"thr":0.022570500212265428,"lv":0.1385363370241078,"rv":-0.8118691637133524},{"j":23,"thr":0.349569623878059,"lv":0.13649144343504163,"rv":-0.8071375869865117},{"j":38,"thr":0.39138450961272964,"lv":0.21288577869043687,"rv":-0.5105153105975321},{"j":23,"thr":0.26736565416055363,"lv":0.2005290194861103,"rv":-0.5096210080835676},{"j":39,"thr":0.750314907930665,"lv":0.16405101827693677,"rv":-0.59949253032044},{"j":21,"thr":0.2243750000000091,"lv":0.47034517740359866,"rv":-0.20529678458882453},{"j":3,"thr":0.05242034335559036,"lv":0.12328058918614004,"rv":-0.7391705604308849},{"j":42,"thr":1.652821666873863,"lv":0.1431738353332705,"rv":-0.6260997295112691},{"j":23,"thr":0.349569623878059,"lv":0.11754688347539244,"rv":-0.7302132048451494},{"j":38,"thr":0.23304094478317455,"lv":0.3955692928679507,"rv":-0.22425607118165172},{"j":31,"thr":0.022570500212265428,"lv":0.11394305840192188,"rv":-0.7147212687158198},{"j":23,"thr":0.09982521861922661,"lv":0.5866540951222311,"rv":-0.14344661562583125},{"j":21,"thr":0.28125,"lv":0.11815230515493169,"rv":-0.6459071713000389},{"j":9,"thr":1.242453324894,"lv":0.365502185356391,"rv":-0.20389035562965066},{"j":31,"thr":0.022570500212265428,"lv":0.1052078692230363,"rv":-0.6737573015676482},{"j":37,"thr":0.073226080180579,"lv":0.2810030686230007,"rv":-0.26056344075211313},{"j":23,"thr":0.349569623878059,"lv":0.10191814220156,"rv":-0.6574783936222295},{"j":3,"thr":0.05242034335559036,"lv":0.10101073240613122,"rv":-0.6417918346086943},{"j":42,"thr":1.652821666873863,"lv":0.11621503049596084,"rv":-0.5428008294536618},{"j":23,"thr":0.09982521861922661,"lv":0.5205895006974051,"rv":-0.12467213672271694},{"j":31,"thr":0.022570500212265428,"lv":0.09233814236061945,"rv":-0.6179372782859603},{"j":26,"thr":0.37422073532698646,"lv":-0.07260547904404009,"rv":0.8835349483225807},{"j":22,"thr":0.4258761053682919,"lv":0.1286492248924337,"rv":-0.4543418941725794},{"j":3,"thr":0.05242034335559036,"lv":0.09289156606314326,"rv":-0.6009042772098843},{"j":9,"thr":1.242453324894,"lv":0.3168761872552112,"rv":-0.17697114401403222},{"j":38,"thr":0.23304094478317455,"lv":0.3111484135584354,"rv":-0.17178620626671195},{"j":26,"thr":0.37422073532698646,"lv":-0.06768244663947744,"rv":0.8287201935910086},{"j":31,"thr":0.022570500212265428,"lv":0.08914364351141058,"rv":-0.5946908027090169},{"j":23,"thr":0.4821189507226624,"lv":0.06443702677081993,"rv":-0.8199954694082537},{"j":39,"thr":0.750314907930665,"lv":0.11228451649619546,"rv":-0.44645132122127634},{"j":26,"thr":0.37422073532698646,"lv":-0.06648809459775339,"rv":0.7952720518175527},{"j":42,"thr":1.652821666873863,"lv":0.10071073687335753,"rv":-0.47823602233492735},{"j":23,"thr":0.4821189507226624,"lv":0.05942072759779287,"rv":-0.7825681375676877},{"j":38,"thr":0.39138450961272964,"lv":0.1367067446352411,"rv":-0.34378067339070456},{"j":26,"thr":0.37422073532698646,"lv":-0.06411741997722098,"rv":0.7603213130423889},{"j":3,"thr":0.05242034335559036,"lv":0.0819828496329599,"rv":-0.5442350008408401},{"j":23,"thr":0.26736565416055363,"lv":0.13136830341200217,"rv":-0.3416564632754768},{"j":27,"thr":0.051962280194537344,"lv":-0.5124330202554498,"rv":0.08442401866652958},{"j":20,"thr":0.045312499999965894,"lv":0.5050917552646461,"rv":-0.09079006296403432},{"j":31,"thr":0.022570500212265428,"lv":0.07912616653401579,"rv":-0.5549387320432008},{"j":28,"thr":0.1347520175449072,"lv":-0.4567661171476983,"rv":0.0889203375614254},{"j":9,"thr":1.242453324894,"lv":0.2741037120218639,"rv":-0.1534202647917769},{"j":41,"thr":1.1230607191554993,"lv":0.13904873121207031,"rv":-0.29702134523478274},{"j":26,"thr":0.37422073532698646,"lv":-0.06014470504338624,"rv":0.7157550984783924},{"j":23,"thr":0.4821189507226624,"lv":0.054752161153603714,"rv":-0.731351339078966},{"j":38,"thr":0.39138450961272964,"lv":0.1273518397528284,"rv":-0.31920109929006124}],"meta":{"version":"1000board-train462","trained_on":"train split 462 of 957 labeled (921 usable), seed 20261226","conformal_q":0.6879,"cal_n":228,"nominal_coverage":0.9,"test_n":231,"test_auc":0.851,"test_auc_ci":[0.79,0.904],"test_coverage_main_split":0.883,"coverage_median_20repeats":0.897,"abstain_median_20repeats":0.289,"tierA_test_auc":0.828,"tierB_test_auc":0.89,"rotate_pin_fix":"2026-12-29 DSN (rotate) sublist pins; 580/957 boards feature-changed; supersedes AUC0.839 caliber"}};
if(typeof module!=="undefined")module.exports=MODEL;

// 由 delivery/data/ood_reference.json 生成, 勿手改
const OOD_REF={"n_train":247,"features":["cut19_cross_per_mm_max","cut19_frac_over08","cut19_ratio_max","cut19_ratio_mean","cut19_ratio_p90","cut19_ratio_std","cut19_top2_mean","devdens_p95","devdens_p99","devdens_peak","devdens_smooth_peak","pin_edge_frac_lt05","pin_edge_frac_lt2","pin_in_overflow_frac","pin_nn_frac_lt0.3","pin_nn_frac_lt0.5","pin_nn_frac_lt0.8","pin_nn_frac_lt1.27","pin_nn_p25","pin_rudy_at_pin_p90","pindens_p95","pindens_p99","pindens_peak","pindens_smooth_peak","pinrudy_p50","pinrudy_p75","pinrudy_p90","pinrudy_p95","pinrudy_p99","pinrudy_peak","pinrudy_top1pct_mean","rudy_over_0.5cap_frac","rudy_over_0.8cap_frac","rudy_over_1.0cap_frac","rudy_over_1.5cap_frac","rudy_overflow_frac_pos","rudy_overflow_p95","rudy_p50","rudy_p75","rudy_p90","rudy_p95","rudy_p99","rudy_peak","rudy_top1pct_mean"],"stats":{"cut19_cross_per_mm_max":{"median":0.26021025178758256,"scale":0.14049644663532213,"lo":0,"hi":1.1878434223960523,"log":true},"cut19_frac_over08":{"median":0,"scale":1e-9,"lo":0,"hi":0,"log":false},"cut19_ratio_max":{"median":0.06687062937062938,"scale":0.041339883414968415,"lo":0,"hi":0.513,"log":false},"cut19_ratio_mean":{"median":0.02688959252377263,"scale":0.018396365121960558,"lo":0,"hi":0.12335526315789476,"log":false},"cut19_ratio_p90":{"median":0.05220000000000003,"scale":0.03532788486064508,"lo":0,"hi":0.38790000000000024,"log":false},"cut19_ratio_std":{"median":0.01843721150243902,"scale":0.012746902868363335,"lo":0,"hi":0.14989750480239283,"log":false},"cut19_top2_mean":{"median":0.0642857142857143,"scale":0.040046903507605175,"lo":0,"hi":0.49275,"log":false},"devdens_p95":{"median":2,"scale":0.7412898443291327,"lo":1,"hi":4,"log":false},"devdens_p99":{"median":2,"scale":0.7412898443291327,"lo":1,"hi":5,"log":false},"devdens_peak":{"median":1.3862943611198906,"scale":0.37866984712082336,"lo":0.6931471805599453,"hi":2.0794415416798357,"log":true},"devdens_smooth_peak":{"median":1.1714173290414156,"scale":0.20158170161871156,"lo":0.6306898256261987,"hi":1.7865375252469033,"log":true},"pin_edge_frac_lt05":{"median":0,"scale":0.0390625,"lo":0,"hi":0.15625,"log":false},"pin_edge_frac_lt2":{"median":0.023715415019762844,"scale":0.07613405166861482,"lo":0,"hi":0.7272727272727273,"log":false},"pin_in_overflow_frac":{"median":0,"scale":0.06349206349206349,"lo":0,"hi":0.25396825396825395,"log":false},"pin_nn_frac_lt0.3":{"median":0,"scale":0.10948905109489052,"lo":0,"hi":0.43795620437956206,"log":false},"pin_nn_frac_lt0.5":{"median":0,"scale":0.10948905109489052,"lo":0,"hi":0.43795620437956206,"log":false},"pin_nn_frac_lt0.8":{"median":0,"scale":0.15384615384615385,"lo":0,"hi":0.6153846153846154,"log":false},"pin_nn_frac_lt1.27":{"median":0,"scale":0.028262684696644492,"lo":0,"hi":0.7692307692307693,"log":false},"pin_nn_p25":{"median":2.8,"scale":1.571355064029394,"lo":0.005,"hi":19.887936041731432,"log":false},"pin_rudy_at_pin_p90":{"median":0.9192789630097744,"scale":0.3277177782899814,"lo":0,"hi":2.0670844642708746,"log":true},"pindens_p95":{"median":0.125,"scale":0.046330615270570794,"lo":0,"hi":0.625,"log":false},"pindens_p99":{"median":0.25,"scale":0.09266123054114159,"lo":0.0625,"hi":1.0625,"log":false},"pindens_peak":{"median":0.4054651081081644,"scale":0.19448796476463381,"lo":0.22314355131420976,"hi":1.1192315758708453,"log":true},"pindens_smooth_peak":{"median":0.19058807602968936,"scale":0.12379140396686672,"lo":0.09317722485418328,"hi":0.8249375565410277,"log":true},"pinrudy_p50":{"median":0.0027575704721549263,"scale":0.009359911321083356,"lo":0,"hi":0.13702450813010983,"log":true},"pinrudy_p75":{"median":0.024749457983332914,"scale":0.027285996933054314,"lo":0,"hi":0.33985735615480983,"log":true},"pinrudy_p90":{"median":0.06728541313979673,"scale":0.0663087870906092,"lo":0,"hi":0.7141612182582597,"log":true},"pinrudy_p95":{"median":0.11435960965685209,"scale":0.11032805877675095,"lo":0,"hi":0.8791878357040986,"log":true},"pinrudy_p99":{"median":0.3030099907572333,"scale":0.3023564201217275,"lo":0,"hi":1.8769735277514767,"log":true},"pinrudy_peak":{"median":0.6195202515186856,"scale":0.5009425022709336,"lo":0,"hi":3.2455726964303135,"log":true},"pinrudy_top1pct_mean":{"median":0.4279455202800917,"scale":0.3844689733921147,"lo":0,"hi":2.0973121574962064,"log":true},"rudy_over_0.5cap_frac":{"median":0.0017075257228423724,"scale":0.008189137161752891,"lo":0,"hi":0.11037720786338273,"log":true},"rudy_over_0.8cap_frac":{"median":0,"scale":0.00045230387861200843,"lo":0,"hi":0.05486357350554107,"log":true},"rudy_over_1.0cap_frac":{"median":0,"scale":0.007752093267982627,"lo":0,"hi":0.03100837307193051,"log":true},"rudy_over_1.5cap_frac":{"median":0,"scale":0.0023086433805924646,"lo":0,"hi":0.009234573522369859,"log":true},"rudy_overflow_frac_pos":{"median":0,"scale":0.007752093267982627,"lo":0,"hi":0.03100837307193051,"log":true},"rudy_overflow_p95":{"median":0,"scale":1e-9,"lo":0,"hi":0,"log":true},"rudy_p50":{"median":0.052906585753127115,"scale":0.09630703421689202,"lo":0,"hi":0.6536658315433059,"log":true},"rudy_p75":{"median":0.2455002694175268,"scale":0.19328660570324552,"lo":0,"hi":0.8853958334156882,"log":true},"rudy_p90":{"median":0.44922314383492534,"scale":0.25473995112865866,"lo":0,"hi":1.2653762023355104,"log":true},"rudy_p95":{"median":0.6035709283642432,"scale":0.2827837966526129,"lo":0,"hi":1.5484425649003402,"log":true},"rudy_p99":{"median":0.9317913824682866,"scale":0.374028685625824,"lo":0,"hi":2.0033934820444106,"log":true},"rudy_peak":{"median":1.2917838117587943,"scale":0.4492457893457364,"lo":0,"hi":2.53842434040425,"log":true},"rudy_top1pct_mean":{"median":1.0704384517757546,"scale":0.3632642051053611,"lo":0,"hi":2.202658564462138,"log":true}},"score_p50":0.893,"score_p95":2.1634999999999995,"exceed_p95":0,"threshold_score":2.1634999999999995,"threshold_exceed":1,"train_flag_rate":0.05263157894736842};
if(typeof module!=="undefined")module.exports=OOD_REF;

// pRoute 预测核心: 44 结构特征 + GBM, 与 delivery/struct_features.py 同口径移植.
// 输入 board: {layers, boundary:[[x,y]...](um), components:[{id,x,y,rot,side}],
//              pins:[{comp,num,x,y,net}]}
// 器件密度 bbox 由该器件焊盘包围盒近似 (Python .eprj3 路径同此; DSN 路径用
// footprint outline, 两者 devdens 略有差, 见 plugin/README.md).
'use strict';
const G = 128, PITCH = 0.45;
const POWER_RE = /(GND|VCC|VDD|VSS|VBAT|VBUS|VIN|VOUT|PWR|EARTH|3V3|5V|12V|1V8|2V5|V33|V18|V3V3|\+\d+V)/i;

function percentile(sorted, q) { // numpy linear
  if (!sorted.length) return 0;
  const pos = (sorted.length - 1) * q / 100, lo = Math.floor(pos), hi = Math.ceil(pos);
  return sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo);
}
function pctOf(arr, q) { return percentile([...arr].sort((a, b) => a - b), q); }
function mean(a) { return a.reduce((s, v) => s + v, 0) / Math.max(a.length, 1); }

class Grid {
  constructor(pts) {
    const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
    this.x0 = Math.min(...xs); this.x1 = Math.max(...xs);
    this.y0 = Math.min(...ys); this.y1 = Math.max(...ys);
    const w = Math.max(this.x1 - this.x0, 1), h = Math.max(this.y1 - this.y0, 1);
    this.scale = (G - 4) / Math.max(w, h); this.cell = 1 / this.scale;
    this.ox = (G - w * this.scale) / 2; this.oy = (G - h * this.scale) / 2;
  }
  xy(x, y) { return [this.ox + (x - this.x0) * this.scale, G - 1 - (this.oy + (y - this.y0) * this.scale)]; }
  rectAdd(img, xa, ya, xb, yb, val) {
    const [ca, ra] = this.xy(xa, ya), [cb, rb] = this.xy(xb, yb);
    const c0 = Math.max(Math.floor(Math.min(ca, cb)), 0), c1 = Math.min(Math.ceil(Math.max(ca, cb)), G);
    const r0 = Math.max(Math.floor(Math.min(ra, rb)), 0), r1 = Math.min(Math.ceil(Math.max(ra, rb)), G);
    for (let r = r0; r < r1; r++) for (let c = c0; c < c1; c++) img[r * G + c] += val;
  }
  pointAdd(img, x, y, val = 1) {
    const [c, r] = this.xy(x, y), ci = Math.round(c), ri = Math.round(r);
    if (ci >= 0 && ci < G && ri >= 0 && ri < G) img[ri * G + ci] += val;
  }
}
function blur3(img) {
  const k = [0.25, 0.5, 0.25], tmp = new Float64Array(G * G), out = new Float64Array(G * G);
  const at = (a, r, c) => a[Math.min(Math.max(r, 0), G - 1) * G + Math.min(Math.max(c, 0), G - 1)];
  for (let r = 0; r < G; r++) for (let c = 0; c < G; c++)
    tmp[r * G + c] = k[0] * at(img, r, c - 1) + k[1] * at(img, r, c) + k[2] * at(img, r, c + 1);
  for (let r = 0; r < G; r++) for (let c = 0; c < G; c++)
    out[r * G + c] = k[0] * at(tmp, r - 1, c) + k[1] * at(tmp, r, c) + k[2] * at(tmp, r + 1, c);
  return out;
}
function boardMask(grid, boundary) {
  const mask = new Uint8Array(G * G);
  if (boundary.length < 3) { const t = new Float64Array(G * G); grid.rectAdd(t, grid.x0, grid.y0, grid.x1, grid.y1, 1); t.forEach((v, i) => mask[i] = v > 0 ? 1 : 0); return mask; }
  const poly = boundary.map(p => grid.xy(p[0], p[1]));
  for (let r = 0; r < G; r++) for (let c = 0; c < G; c++) {
    const cc = c + 0.5, rr = r + 0.5; let inside = false;
    for (let i = 0; i < poly.length; i++) {
      const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % poly.length];
      if (y1 === y2) continue;
      if (((y1 > rr) !== (y2 > rr)) && cc < (x2 - x1) * (rr - y1) / (y2 - y1) + x1) inside = !inside;
    }
    mask[r * G + c] = inside ? 1 : 0;
  }
  return mask;
}

function structFeatures(board) {
  const boundary = board.boundary && board.boundary.length >= 2 ? board.boundary
    : (() => { const xs = board.pins.map(p => p.x), ys = board.pins.map(p => p.y);
        return [[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]]; })();
  const grid = new Grid(boundary), mask = boardMask(grid, boundary);
  const dev = new Float64Array(G * G), pin = new Float64Array(G * G);
  const pinsByComp = {};
  for (const p of board.pins) (pinsByComp[p.comp] = pinsByComp[p.comp] || []).push(p);
  for (const c of board.components) {
    const ps = pinsByComp[c.id] || [];
    if (!ps.length) { grid.pointAdd(dev, c.x, c.y); continue; }
    const xs = ps.map(p => p.x), ys = ps.map(p => p.y);
    grid.rectAdd(dev, Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys), 1);
  }
  for (const p of board.pins) grid.pointAdd(pin, p.x, p.y);
  const pinBlur = blur3(pin);
  const layers = Math.max(board.layers || 2, 1), cap = layers / PITCH;
  const nets = {};
  if (board.nets) for (const [n, ps] of Object.entries(board.nets)) nets[n] = ps.map(q => ({ x: q[0], y: q[1] }));
  else for (const p of board.pins) if (p.net) (nets[p.net] = nets[p.net] || []).push(p);
  const sig = Object.entries(nets).filter(([n, ps]) => ps.length >= 2 && !POWER_RE.test(n)).map(([, ps]) => ps);
  const bx = boundary.map(p => p[0]), by = boundary.map(p => p[1]);
  const x0 = Math.min(...bx), x1 = Math.max(...bx), y0 = Math.min(...by), y1 = Math.max(...by);
  const wMm = (x1 - x0) / 1000, hMm = (y1 - y0) / 1000, GG = 64;
  const rudy = new Float64Array(GG * GG), pinrudy = new Float64Array(GG * GG);
  const cw = (x1 - x0) / GG, chh = (y1 - y0) / GG;
  const clip = (v, hi) => Math.min(Math.max(v, 0), hi);
  for (const ps of sig) {
    const xs = ps.map(p => p.x), ys = ps.map(p => p.y);
    const bw = Math.max(Math.max(...xs) - Math.min(...xs), cw), bh = Math.max(Math.max(...ys) - Math.min(...ys), chh);
    const demand = ((bw + bh) / 1000) / ((bw / 1000) * (bh / 1000));
    const c0 = clip(Math.floor((Math.min(...xs) - x0) / cw), GG - 1), c1 = clip(Math.floor((Math.max(...xs) - x0) / cw), GG - 1);
    const r0 = clip(Math.floor((Math.min(...ys) - y0) / chh), GG - 1), r1 = clip(Math.floor((Math.max(...ys) - y0) / chh), GG - 1);
    const pr = demand * ps.length / Math.max((bw + bh) / 1000, 1e-9);
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) { rudy[r * GG + c] += demand; pinrudy[r * GG + c] += pr; }
  }
  const f = {};
  for (const [nm, m] of [['rudy', rudy], ['pinrudy', pinrudy]]) {
    const flat = [...m], sorted = [...flat].sort((a, b) => a - b);
    for (const q of [50, 75, 90, 95, 99]) f[`${nm}_p${q}`] = percentile(sorted, q);
    f[`${nm}_peak`] = sorted[sorted.length - 1];
    const k = Math.max(Math.floor(0.01 * flat.length), 1);
    f[`${nm}_top1pct_mean`] = mean(sorted.slice(-k));
  }
  for (const t of [0.5, 0.8, 1.0, 1.5]) f[`rudy_over_${t}cap_frac`] = mean([...rudy].map(v => v > t * cap ? 1 : 0));
  const ov = [...rudy].map(v => Math.max(v - cap, 0));
  f.rudy_overflow_p95 = pctOf(ov, 95);
  f.rudy_overflow_frac_pos = mean(ov.map(v => v > 0 ? 1 : 0));
  for (const [nm, img] of [['devdens', dev], ['pindens', pinBlur]]) {
    const m = []; for (let i = 0; i < G * G; i++) if (mask[i]) m.push(img[i]);
    const vals = m.length ? m : [...img];
    f[`${nm}_p95`] = pctOf(vals, 95); f[`${nm}_p99`] = pctOf(vals, 99);
    f[`${nm}_peak`] = Math.max(...vals);
    const sm = blur3(blur3(img)); let peak = -Infinity;
    for (let i = 0; i < G * G; i++) if (!m.length || mask[i]) peak = Math.max(peak, sm[i]);
    f[`${nm}_smooth_peak`] = peak;
  }
  const ratios = [], crossd = [];
  for (const [axis, lo, hi, lenMm] of [[0, x0, x1, hMm], [1, y0, y1, wMm]]) {
    for (let i = 0; i < 19; i++) {
      const q = 0.05 + i * (0.9 / 18), c = lo + q * (hi - lo); let cc = 0;
      for (const ps of sig) {
        const k = ps.filter(p => (axis === 0 ? p.x : p.y) < c).length;
        if (k > 0 && k < ps.length) cc += Math.min(k, ps.length - k);
      }
      ratios.push(lenMm > 0 ? cc / (lenMm / PITCH * layers) : 0);
      crossd.push(lenMm > 0 ? cc / lenMm : 0);
    }
  }
  f.cut19_ratio_max = Math.max(...ratios); f.cut19_ratio_p90 = pctOf(ratios, 90);
  f.cut19_ratio_mean = mean(ratios);
  f.cut19_ratio_std = Math.sqrt(mean(ratios.map(v => (v - f.cut19_ratio_mean) ** 2)));
  f.cut19_top2_mean = mean([...ratios].sort((a, b) => a - b).slice(-2));
  f.cut19_cross_per_mm_max = Math.max(...crossd);
  f.cut19_frac_over08 = mean(ratios.map(v => v > 0.8 ? 1 : 0));
  // 引脚可达性
  const pins = board.pins, nnOther = [];
  for (let i = 0; i < pins.length; i++) {
    let best = Infinity;
    for (let j = 0; j < pins.length; j++) {
      if (i === j || pins[j].comp === pins[i].comp) continue;
      const d = Math.hypot(pins[i].x - pins[j].x, pins[i].y - pins[j].y);
      if (d < best) best = d;
    }
    nnOther.push(best / 1000);
  }
  const finite = nnOther.filter(Number.isFinite);
  for (const t of [0.3, 0.5, 0.8, 1.27]) f[`pin_nn_frac_lt${t}`] = mean(nnOther.map(v => v < t ? 1 : 0));
  f.pin_nn_p25 = pctOf(finite, 25);
  const edge = pins.map(p => {
    let best = Infinity;
    for (let i = 0; i < boundary.length; i++) {
      const a = boundary[i], b = boundary[(i + 1) % boundary.length];
      const abx = b[0] - a[0], aby = b[1] - a[1], L2 = abx * abx + aby * aby;
      const t = L2 === 0 ? 0 : Math.min(Math.max(((p.x - a[0]) * abx + (p.y - a[1]) * aby) / L2, 0), 1);
      best = Math.min(best, Math.hypot(p.x - (a[0] + t * abx), p.y - (a[1] + t * aby)));
    }
    return best / 1000;
  });
  f.pin_edge_frac_lt05 = mean(edge.map(v => v < 0.5 ? 1 : 0));
  f.pin_edge_frac_lt2 = mean(edge.map(v => v < 2 ? 1 : 0));
  const atPin = pins.map(p => {
    const c = clip(Math.floor((p.x - x0) / cw), GG - 1), r = clip(Math.floor((p.y - y0) / chh), GG - 1);
    return rudy[r * GG + c];
  });
  f.pin_in_overflow_frac = mean(atPin.map(v => v > cap ? 1 : 0));
  f.pin_rudy_at_pin_p90 = pctOf(atPin, 90);
  // 拥塞热点: rudy 64x64 峰值格中心 (um)
  let peakIdx = 0; rudy.forEach((v, i) => { if (v > rudy[peakIdx]) peakIdx = i; });
  const hotspot = { x: x0 + ((peakIdx % GG) + 0.5) * cw, y: y0 + (Math.floor(peakIdx / GG) + 0.5) * chh, rudy: rudy[peakIdx], cap };
  return { features: f, hotspot, rudy64: [...rudy], cap, extent: { x0, x1, y0, y1 }, boundary_effective: boundary };
}

const Q = 0.6879; // 千板版: train462拟合, cal228 split conformal, test231覆盖0.883(名义0.90), 20次重复中位0.897, 弃权26.4%
const _OOD = (typeof OOD_REF !== 'undefined') ? OOD_REF
  : (typeof require !== 'undefined' ? require('./ood.js') : null);
function oodAssess(features, board) {
  if (!_OOD) return { ood: false, score: null, exceed: null, reason: [], worst_features: [], geometry_reason: null };
  let sum = 0, exceed = 0; const worst = [];
  for (const n of _OOD.features) {
    const st = _OOD.stats[n];
    let v = features[n] ?? 0; if (st.log) v = Math.log1p(Math.max(v, 0));
    const z = (v - st.median) / st.scale;
    sum += Math.min(z * z, 25);
    if (v < st.lo || v > st.hi) { exceed++; worst.push([Math.abs(z), n]); }
  }
  const score = Math.sqrt(sum / _OOD.features.length);
  // reason 与判定同源: score 是 44 特征 z 分数 RMS, exceed=0 时合起来仍可超限
  const reason = [];
  if (score > _OOD.threshold_score) reason.push('score');
  if (exceed > _OOD.threshold_exceed) reason.push('exceed');
  let ood = reason.length > 0;
  let geo = null;
  const bx = board.boundary.map(q => q[0]), by = board.boundary.map(q => q[1]);
  const wMm = (Math.max(...bx) - Math.min(...bx)) / 1000, hMm = (Math.max(...by) - Math.min(...by)) / 1000;
  const aspect = Math.max(wMm, hMm) / Math.max(Math.min(wMm, hMm), 1e-9);
  const cellUm = Math.max(wMm, hMm) * 1000 / 124;
  if (aspect >= 4) { ood = true; geo = `长宽比 ${aspect.toFixed(1)}>=4 长条板`; reason.push('geometry'); }
  else if (cellUm > 1000) { ood = true; geo = `网格格边长 ${cellUm.toFixed(0)}um>1000um`; reason.push('geometry'); }
  worst.sort((a, b) => b[0] - a[0]);
  return { ood, score: +score.toFixed(3), exceed, reason, threshold_score: +_OOD.threshold_score.toFixed(3),
           threshold_exceed: _OOD.threshold_exceed, worst_features: worst.slice(0, 5).map(w => w[1]),
           geometry_reason: geo };
}
function oodReasonText(ood) {
  // OOD 原因一句说清, iframe/index/qc 共用口径 (iframe 独立页面内复制同逻辑)。
  // 旧结果无 reason 时按 score/exceed/geometry_reason 现推, 不报「0 个越界」充原因。
  if (!ood || !ood.ood) return '';
  const reason = (Array.isArray(ood.reason) && ood.reason.length) ? ood.reason : [
    ...(ood.score != null && ood.threshold_score != null && ood.score > ood.threshold_score ? ['score'] : []),
    ...(ood.exceed != null && ood.threshold_exceed != null && ood.exceed > ood.threshold_exceed ? ['exceed'] : []),
    ...(ood.geometry_reason ? ['geometry'] : []),
  ];
  const parts = [];
  if (reason.includes('score')) parts.push(ood.exceed === 0
    ? `单个特征都没越界，合起来的偏离分数 ${ood.score} 超过参考上限 ${ood.threshold_score}`
    : `有 ${ood.exceed} 个特征越界，偏离分数 ${ood.score} 超过参考上限 ${ood.threshold_score}`);
  else if (reason.includes('exceed')) parts.push(`有 ${ood.exceed} 个特征越界`);
  if (reason.includes('geometry')) parts.push(ood.geometry_reason || '板子形状超出参考范围');
  return parts.length ? parts.join('；') : '特征超出 OOD 参考分布(247板)';
}
function ruleFeatures(board) {
  // 规则辅助量, 不进GBM: board.rules 由入口尽力读取, 缺失明标 unknown
  const r = board.rules || {};
  const pitchMm = (r.width_um && r.clearance_um) ? (r.width_um + r.clearance_um) / 1000 : null;
  const bx = board.boundary.map(q => q[0]), by = board.boundary.map(q => q[1]);
  const area = Math.max((Math.max(...bx) - Math.min(...bx)) * (Math.max(...by) - Math.min(...by)), 1);
  let koArea = 0; const kos = board.keepouts || [];
  for (const k of kos) koArea += Math.abs(k[2] - k[0]) * Math.abs(k[3] - k[1]);
  return { rule_width_um: r.width_um ?? null, rule_clearance_um: r.clearance_um ?? null,
    rule_via_diam_um: r.via_diam_um ?? null,
    rule_pitch_mm: pitchMm ? +pitchMm.toFixed(3) : null,
    rule_pitch_ratio_vs_model: pitchMm ? +(pitchMm / PITCH).toFixed(3) : null,
    keepout_count: kos.length, keepout_area_frac: +Math.min(koArea / area, 1).toFixed(4),
    rule_known: !!pitchMm,
    rule_caution: pitchMm ? (pitchMm / PITCH >= 0.7 && pitchMm / PITCH <= 1.5 ? null
      : '规则 pitch 与模型容量假设差 >1.5 倍, 概率仅供参考')
      : '未读到设计规则, 模型对规则失明, 概率仅供参考' };
}
function predict(board, model) {
  const { features, hotspot, rudy64, cap, extent, boundary_effective } = structFeatures(board);
  let F = model.init;
  for (const st of model.stumps) {
    const c = model.features[st.j]; let v = features[c] ?? 0;
    if (model.log_features.includes(c)) v = Math.log1p(Math.max(v, 0));
    F += model.lr * (v <= st.thr ? st.lv : st.rv);
  }
  const p = 1 / (1 + Math.exp(-F));
  const ood = oodAssess(features, board);
  let set = (1 - Q < p && p < Q) ? '{0,1}' : (p >= Q ? '{1}' : '{0}');
  let advice = { '{0,1}': '不确定: 快速档先跑, 失败优先升级高努力', '{1}': '快速档大概率成功', '{0}': '快速档大概率失败, 直接高努力或改布局' }[set];
  if (ood.ood) { set = '{0,1}'; advice = 'OOD 弃权: 特征超出 OOD 参考分布(247板), p 仅供参考, 不做 triage 判定'; }
  return { p_fast_success: p, confidence_0_100: p * 100, conformal_set: set, triage_advice: advice,
           components: board.components.length, pins: board.pins.length, layers: board.layers || 2,
           hotspot, rudy64, cap, extent, boundary_effective, features, ood, rule_features: ruleFeatures(board),
           conformal_coverage_test: 0.883, conformal_coverage_median20: 0.897 };
}
if (typeof module !== 'undefined') module.exports = { structFeatures, predict, Q, oodAssess, oodReasonText, ruleFeatures };

// pRoute 质检层标注 (插件侧): 与 delivery/qc_agent.py 同 schema proute-qc/1.
// AI 画板 -> annotate 标注最可能出问题处 -> AI 按 action 改 -> recheck 复检.
// 判定确定性, 热点未校准只标位置. 经 eda.sys_ExternalApi.register 暴露给
// 其他扩展/独立脚本/runApi: external.proute.annotate() / .recheck(prev)
'use strict';
// 输出契约与规则模式开关与 delivery/qc_agent.py 同口径:
// mode model(默认,GBM+共形,p已校准)|rule(三特征手写分数,未校准非概率)|both(模型判定+规则对照)
const QC_MODES = ['model', 'rule', 'both'];
const HAND_FEATURES = ['pindens_smooth_peak', 'cut19_ratio_mean', 'rudy_overflow_frac_pos'];
function qcContract(mode) {
  return { schema: 'proute-qc/1', contract_version: 1, producer: 'pRoute plugin v0.3.0', mode,
    p_definition: 'p_fast_success = P(FreeRouting 快速档 max_passes=3/180s 完整布通 | 布局/网表/规则/路由器/努力/种子); 非嘉立创布通保证',
    verdict_enum: ['pass', 'revise', 'abstain'],
    finding_required_fields: ['id', 'severity', 'kind', 'detail', 'action'],
    severity_enum: ['high', 'medium', 'low'],
    calibrated_fields: mode !== 'rule' ? ['p_fast_success', 'conformal_set'] : [],
    uncalibrated_fields: ['findings[kind=congestion_hotspot_uncalibrated]', 'rule_score'],
    abstain_semantics: 'verdict=abstain 时 p/rule_score 仅供参考, 调用方不得据此放行或否决',
    null_semantics: 'mode=rule 时 p_fast_success/conformal_set 为 null(规则分数不是概率)',
    model: { kind: 'gbm_struct44', train_n: 462, cal_n: 228, test_n: 231, test_auc: 0.851,
             a_tier_auc: 0.828, q: 0.6879, coverage_test: 0.883, coverage_median20: 0.897, ood_reference_n: 247 },
    rule: { kind: 'hand3_rankavg', features: HAND_FEATURES, test231_auc: 0.807, calibrated: false,
            bands: { 'pass>=': 0.66, 'revise<=': 0.33, else: 'abstain' },
            note: '组合事后选定有选择偏差; 分数经 247 板参考分布近似 CDF 映射, 非概率' } };
}
function qcRuleScore(features) {
  let ref = (typeof OOD_REF !== 'undefined') ? OOD_REF.stats : null;
  if (!ref && typeof require !== 'undefined') { try { ref = require('./ood.js').stats; } catch (e) {} }
  if (!ref || !features) return null;
  const cdfs = HAND_FEATURES.map(n => {
    const st = ref[n];
    const v = st.log ? Math.log1p(Math.max(features[n] || 0, 0)) : (features[n] || 0);
    const z = (v - st.median) / st.scale;
    return 1 / (1 + Math.exp(-1.702 * z));
  });
  return +(1 - cdfs.reduce((a, b) => a + b, 0) / cdfs.length).toFixed(3);
}
function qcRuleBand(score) { return score >= 0.66 ? 'pass' : (score <= 0.33 ? 'revise' : 'abstain'); }

function qcBoardExtentUm(board) {
  // 实机重建板可能读不到板框: 与 predict 一样退到引脚包围盒, 不许算出 NaN 热点
  const boundary = (board.boundary || []).filter(q => q && Number.isFinite(q[0]) && Number.isFinite(q[1]));
  const pts = boundary.length >= 2 ? boundary
    : (board.pins || []).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y)).map(p => [p.x, p.y]);
  if (!pts.length) return { x0: 0, x1: 0, y0: 0, y1: 0 };
  const bx = pts.map(q => q[0]), by = pts.map(q => q[1]);
  return { x0: Math.min(...bx), x1: Math.max(...bx), y0: Math.min(...by), y1: Math.max(...by) };
}
function qcHotspots(board, topk = 5, grid = 16) {
  const { x0, x1, y0, y1 } = qcBoardExtentUm(board);
  const cw = (x1 - x0) / grid, ch = (y1 - y0) / grid, cells = {};
  for (const pin of board.pins) {
    const i = cw ? Math.min(grid - 1, Math.max(0, Math.floor((pin.x - x0) / cw))) : 0;
    const j = ch ? Math.min(grid - 1, Math.max(0, Math.floor((pin.y - y0) / ch))) : 0;
    (cells[i + ',' + j] = cells[i + ',' + j] || []).push(pin);
  }
  return Object.entries(cells).sort((a, b) => b[1].length - a[1].length).slice(0, topk)
    .map(([key, pins]) => {
      const [i, j] = key.split(',').map(Number);
      return {
        cell_mm: [+((x0 + (i + .5) * cw) / 1000).toFixed(1), +((y0 + (j + .5) * ch) / 1000).toFixed(1)],
        pins_in_cell: pins.length,
        components: [...new Set(pins.map(p => String(p.comp)))].slice(0, 8),
        nets: [...new Set(pins.map(p => p.net).filter(Boolean))].slice(0, 8),
      };
    });
}

function qcAnnotate(board, r, opts) {
  const mode = (opts && opts.mode) || 'model';
  if (!QC_MODES.includes(mode)) throw new Error('mode 必须是 model|rule|both, 收到 ' + mode);
  const score = mode === 'model' ? null : qcRuleScore(r.features);
  const p = r.p_fast_success;
  let pset = r.conformal_set;
  const findings = [];
  if (r.ood && r.ood.ood) {
    pset = '{0,1}';
    // 打包后 oodReasonText 与本文件同脚本; Node 测试时从 predict.js 取
    const qcOodText = (typeof oodReasonText !== 'undefined') ? oodReasonText : require('./predict.js').oodReasonText;
    findings.push({ id: 'ood', severity: 'high', kind: 'out_of_distribution',
      detail: qcOodText(r.ood),
      action: 'abstain: 不做判定, 交人工或直接高努力布线' });
  }
  let agreement = null;
  if (mode === 'rule') {
    const band = qcRuleBand(score);
    if (band === 'revise') findings.push({ id: 'low_rule_score', severity: 'high', kind: 'routability_rule',
      detail: `手写规则分数 ${score.toFixed(3)} <= 0.33(未校准, 非概率)`,
      action: '改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑' });
    else if (band === 'abstain' && !(r.ood && r.ood.ood))
      findings.push({ id: 'rule_uncertain', severity: 'medium', kind: 'routability_rule',
        detail: `手写规则分数 ${score.toFixed(3)} 落在中间带, 规则模式弃权`,
        action: '快速档先跑, 失败优先升级高努力; 或切 model 模式复检' });
  } else if (pset === '{0}') findings.push({ id: 'low_p', severity: 'high', kind: 'routability',
    detail: `快速档布通概率 p=${p.toFixed(3)}, 预测集 {0}`,
    action: '改布局(疏散热点器件)或直接高努力档, 不要快速档硬跑' });
  else if (pset === '{0,1}' && !(r.ood && r.ood.ood))
    findings.push({ id: 'uncertain', severity: 'medium', kind: 'routability',
      detail: `p=${p.toFixed(3)} 落在共形不确定带, 预测集 {0,1} 弃权`,
      action: '快速档先跑, 失败优先升级高努力; 或先疏散热点再复检' });
  if (mode === 'both') {
    const band = qcRuleBand(score);
    const modelBand = pset === '{1}' ? 'pass' : (pset === '{0}' ? 'revise' : 'abstain');
    agreement = band === modelBand ? 'agree' : 'disagree';
    if (agreement === 'disagree' && band !== 'abstain' && modelBand !== 'abstain')
      findings.push({ id: 'rule_disagree', severity: 'medium', kind: 'rule_vs_model',
        detail: `手写规则分数 ${score.toFixed(3)}(${band}) 与模型判定 ${modelBand} 相反`,
        action: '以模型共形判定为准; 规则分歧提示特征分布或规则失明, 人工看一眼热点' });
  }
  const rules = r.rule_features || {};
  if (!rules.rule_pitch_mm) findings.push({ id: 'rule_unknown', severity: 'medium', kind: 'rules',
    detail: '未读到设计规则, 模型对规则失明',
    action: '画板 AI 补报线宽/间距/过孔, 或确认规则不严于 0.45mm pitch 假设' });
  else if (rules.rule_pitch_ratio_vs_model > 1.2)
    findings.push({ id: 'rule_tight', severity: 'medium', kind: 'rules',
      detail: `规则 pitch 比模型容量假设严 ${rules.rule_pitch_ratio_vs_model} 倍`,
      action: '实际可布通性低于 p, 考虑放宽规则或预留通道' });
  qcHotspots(board).forEach((h, k) => {
    if (k === 0 || h.pins_in_cell >= 8) findings.push({
      id: 'hotspot_' + k, severity: k ? 'medium' : 'high',
      kind: 'congestion_hotspot_uncalibrated',
      detail: `引脚密度热点格 ${h.cell_mm}mm, 格内 ${h.pins_in_cell} 引脚(未校准, 只标位置)`, ...h,
      action: `疏散 ${h.components.slice(0, 4).join(',')} 周边器件或给穿越网络留通道` });
  });
  const verdict = (r.ood && r.ood.ood) ? 'abstain'
    : (mode === 'rule' ? qcRuleBand(score) : (pset === '{1}' ? 'pass' : (pset === '{0}' ? 'revise' : 'abstain')));
  const ext = qcBoardExtentUm(board);
  return {
    schema: 'proute-qc/1', contract: qcContract(mode), mode, abstain: verdict === 'abstain',
    format: 'eda-plugin',
    board_mm: [+((ext.x1 - ext.x0) / 1000).toFixed(1),
               +((ext.y1 - ext.y0) / 1000).toFixed(1)],
    components: r.components, pins: r.pins,
    p_fast_success: mode === 'rule' ? null : +p.toFixed(3),
    conformal_set: mode === 'rule' ? null : pset, q: 0.6879,
    rule_score: score, rule_agreement: agreement,
    coverage_test: 0.883, coverage_median20: 0.897,
    ood: r.ood, rule_features: rules, triage_advice: r.triage_advice,
    findings, verdict,
    next: { pass: '放行快速档布线', revise: '画板 AI 按 findings 修改后调 recheck',
            abstain: '交人工或直接高努力, p 仅供参考' }[verdict],
    caliber: 'p=FreeRouting 快速档布通概率(千板版 train462, test AUC 0.851), 非嘉立创布通保证; 热点未校准只标位置',
  };
}

function qcRecheck(prev, board, r, opts) {
  const cur = qcAnnotate(board, r, opts || { mode: prev.mode || 'model' });
  const prevIds = new Set((prev.findings || []).map(f => f.id));
  const curIds = new Set(cur.findings.map(f => f.id));
  return { schema: 'proute-qc/1', contract: cur.contract, mode: cur.mode,
    recheck: true, abstain: cur.abstain,
    p_before: prev.p_fast_success ?? null, p_after: cur.p_fast_success,
    p_delta: (cur.p_fast_success != null && prev.p_fast_success != null)
      ? +(cur.p_fast_success - prev.p_fast_success).toFixed(3) : null,
    rule_score_before: prev.rule_score ?? null, rule_score_after: cur.rule_score,
    rule_score_delta: (cur.rule_score != null && prev.rule_score != null)
      ? +(cur.rule_score - prev.rule_score).toFixed(3) : null,
    verdict_before: prev.verdict, verdict_after: cur.verdict,
    findings_resolved: [...prevIds].filter(id => !curIds.has(id)).sort(),
    findings_new: [...curIds].filter(id => !prevIds.has(id)).sort(),
    findings_remaining: [...curIds].filter(id => prevIds.has(id)).sort(),
    current: cur };
}

if (typeof module !== 'undefined') module.exports = { qcAnnotate, qcRecheck, qcHotspots, qcBoardExtentUm, qcContract, qcRuleScore, qcRuleBand };

// pRoute 可选 AI 改布局: 用户自填 OpenAI 兼容 API, 模型只提移位 JSON,
// pRoute 确定性校验/钳制移位, 用户确认后才写回 EDA, 写后复检.
// 没填 key 时本模块不联网、不改板, 原预测功能不变.
// 网络走 eda.sys_ClientUrl.request (官方外部请求 API, 需用户开启扩展
// 外部交互权限, 且服务端须允许 CORS); Node 测试注入同形状 mock.
'use strict';
const AI_CONFIG_KEY = 'proute_api_config';
const AI_MAX_MOVES = 8;
const AI_MAX_SHIFT_MM = 10;
const AI_PLAN_MAX_MOVES = 6;
const AI_PLAN_MAX_SHIFT_MM = 6;

function normalizeAiConfig(raw) {
  let cfg = raw;
  if (typeof raw === 'string') { try { cfg = JSON.parse(raw); } catch (e) { cfg = null; } }
  if (!cfg || typeof cfg !== 'object') cfg = {};
  let extra = cfg.extraBody;
  if (typeof extra === 'string') {
    if (!extra.trim()) extra = null;
    else { try { extra = JSON.parse(extra); } catch (e) { throw new Error('高级参数不是合法 JSON 对象'); } }
  }
  if (extra != null && (typeof extra !== 'object' || Array.isArray(extra)))
    throw new Error('高级参数须是 JSON 对象');
  return {
    baseUrl: String(cfg.baseUrl || '').replace(/\s+/g, '').replace(/\/+$/, ''),
    // 输入法会把模型名里的连字符吃成空格 (实机 claude-sonnet-5-6 变
    // claude-sonnet 5 6), 模型 id 本身不含空格, 空格一律还原成连字符
    model: String(cfg.model || '').trim().replace(/\s+/g, '-').replace(/-+/g, '-'),
    apiKey: String(cfg.apiKey || '').trim(),
    extraBody: extra || null,
  };
}
function aiConfigProblems(cfg) {
  const problems = [];
  if (!cfg.apiKey) problems.push('没填 API Key');
  if (!cfg.model) problems.push('没填模型名');
  if (!cfg.baseUrl) problems.push('没填 API 地址');
  else if (!/^https:\/\//i.test(cfg.baseUrl) &&
           !/^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?(\/|$)/i.test(cfg.baseUrl))
    problems.push('API 地址须是 https:// 开头 (本机 localhost 可用 http)');
  return problems;
}
function chatCompletionsUrl(baseUrl) {
  const base = String(baseUrl || '').trim().replace(/\/+$/, '');
  return /\/chat\/completions$/i.test(base) ? base : base + '/chat/completions';
}
function redactSecret(text, secret) {
  let s = String(text == null ? '' : text);
  if (secret) s = s.split(secret).join('***');
  return s;
}

function boardExtentMm(board) {
  const boundary = (board.boundary || []).filter(q => q && Number.isFinite(q[0]) && Number.isFinite(q[1]));
  const pts = boundary.length >= 2 ? boundary
    : (board.pins || []).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y)).map(p => [p.x, p.y]);
  if (!pts.length) return { x0: 0, x1: 0, y0: 0, y1: 0 };
  const xs = pts.map(q => q[0] / 1000), ys = pts.map(q => q[1] / 1000);
  return { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
}
function buildEvacuationPlan(board, annotation, predictFn, model) {
  const ext = boardExtentMm(board);
  const width = Math.max(ext.x1 - ext.x0, 0.001), height = Math.max(ext.y1 - ext.y0, 0.001);
  const cx = (ext.x0 + ext.x1) / 2, cy = (ext.y0 + ext.y1) / 2;
  const quadrants = [
    { name: '左下', center_mm: [ext.x0 + width / 4, ext.y0 + height / 4], pins: 0 },
    { name: '右下', center_mm: [ext.x0 + width * 3 / 4, ext.y0 + height / 4], pins: 0 },
    { name: '左上', center_mm: [ext.x0 + width / 4, ext.y0 + height * 3 / 4], pins: 0 },
    { name: '右上', center_mm: [ext.x0 + width * 3 / 4, ext.y0 + height * 3 / 4], pins: 0 },
  ];
  for (const pin of board.pins || []) {
    const q = (pin.x / 1000 >= cx ? 1 : 0) + (pin.y / 1000 >= cy ? 2 : 0);
    quadrants[q].pins++;
  }
  const hotspots = (annotation.findings || [])
    .filter(f => Array.isArray(f.cell_mm) && f.cell_mm.length >= 2 &&
      Number.isFinite(+f.cell_mm[0]) && Number.isFinite(+f.cell_mm[1]))
    .map(f => ({ id: f.id, cell_mm: [+f.cell_mm[0], +f.cell_mm[1]],
                 pins_in_cell: f.pins_in_cell || null }));
  const primary = hotspots[0] ? hotspots[0].cell_mm : [cx, cy];
  const cells = [];
  for (let j = 0; j < 4; j++) for (let i = 0; i < 4; i++)
    cells.push({ center_mm: [ext.x0 + width * (i + .5) / 4, ext.y0 + height * (j + .5) / 4], pins: 0 });
  for (const pin of board.pins || []) {
    const i = Math.min(3, Math.max(0, Math.floor((pin.x / 1000 - ext.x0) / width * 4)));
    const j = Math.min(3, Math.max(0, Math.floor((pin.y / 1000 - ext.y0) / height * 4)));
    cells[j * 4 + i].pins++;
  }
  const targetCell = [...cells].sort((a, b) => a.pins - b.pins ||
    Math.hypot(b.center_mm[0] - primary[0], b.center_mm[1] - primary[1]) -
    Math.hypot(a.center_mm[0] - primary[0], a.center_mm[1] - primary[1]))[0];
  const target = { name: (targetCell.center_mm[1] >= cy ? '上' : '下') +
      (targetCell.center_mm[0] >= cx ? '右' : '左') + '空区',
    center_mm: targetCell.center_mm, pins: targetCell.pins };
  const vx = target.center_mm[0] - primary[0], vy = target.center_mm[1] - primary[1];
  const sign = (v, span) => Math.abs(v) < span * 0.08 ? 0 : Math.sign(v);
  const sx = sign(vx, width), sy = sign(vy, height);
  const direction = [
    sx > 0 ? '向右' : (sx < 0 ? '向左' : '横向少动'),
    sy > 0 ? '向上' : (sy < 0 ? '向下' : '纵向少动'),
  ].join('、');
  const forbiddenRadius = Math.max(2, Math.min(width, height) / 8);
  // B 版结构 (2026-12-29 Grok 多版对比最优): 主方向幅度 2-6mm、次方向 0-5mm 的
  // 明文宽范围, 模型在范围内自己定具体移位. 之前 F 版逐器件窄范围 (±1.25 围错开
  // 距离) 实测只勉强涨/仍降, 不再收窄; 同向量堆叠仍由校验拦.
  const axisRange = (pos, lo, hi, s, isMain) => {
    if (!s) return [-1, 1];
    const room = s > 0 ? hi - pos - 0.5 : pos - lo - 0.5;
    const cap = Math.max(0, Math.min(AI_PLAN_MAX_SHIFT_MM, room));
    if (!cap) return [0, 0];
    const min = isMain ? Math.min(2, cap) : 0;
    const max = isMain ? cap : Math.min(5, cap);
    const a = +(s * min).toFixed(2), b = +(s * Math.max(min, max)).toFixed(2);
    return [Math.min(a, b), Math.max(a, b)];
  };
  const candidates = board.components
    .filter(c => !c.locked && Number.isFinite(c.x) && Number.isFinite(c.y))
    .map(c => ({ c, d: Math.hypot(c.x / 1000 - primary[0], c.y / 1000 - primary[1]) }))
    .sort((a, b) => a.d - b.d)
    .slice(0, AI_PLAN_MAX_MOVES)
    .map(({ c, d }, i) => {
      const px = c.x / 1000, py = c.y / 1000;
      const radial = d > 0.01 ? [(px - primary[0]) / d, (py - primary[1]) / d] : [sx || 1, sy || 1];
      const tLen = Math.hypot(vx, vy) || 1;
      // 径向离热点为主, 朝空区为辅: 热点另一侧的器件不能跟热点处同方向移, 那会撞回热点
      const blend = [radial[0] + 0.45 * vx / tLen, radial[1] + 0.45 * vy / tLen];
      const csx = Math.abs(blend[0]) < 0.18 ? 0 : Math.sign(blend[0]);
      const csy = Math.abs(blend[1]) < 0.18 ? 0 : Math.sign(blend[1]);
      const stagger = Math.min(AI_PLAN_MAX_SHIFT_MM,
        Math.max([2, 3, 4, 5, 6, 3][i], Math.ceil(forbiddenRadius - d + 1)));
      const bLen = Math.hypot(blend[0], blend[1]) || 1;
      return {
        id: String(c.id), designator: c.designator || '',
        from_mm: [+px.toFixed(2), +py.toFixed(2)],
        distance_to_hotspot_mm: +d.toFixed(2),
        direction_sign: { dx: csx, dy: csy },
        dx_mm_range: axisRange(px, ext.x0, ext.x1, csx, Math.abs(blend[0]) >= Math.abs(blend[1])),
        dy_mm_range: axisRange(py, ext.y0, ext.y1, csy, Math.abs(blend[1]) > Math.abs(blend[0])),
        stagger_hint_mm: stagger,
      };
    });
  const plan = {
    note: '确定性疏散计划, 未校准。只约束移位方向和范围, 不保证 p 上涨, 改完以复检为准。',
    primary_hotspot_mm: primary.map(v => +v.toFixed(2)),
    hotspots,
    quadrant_pin_counts: quadrants.map(q => ({ name: q.name,
      center_mm: q.center_mm.map(v => +v.toFixed(2)), pins: q.pins })),
    emptiest_quadrant: target.name,
    target_cell_pins: target.pins,
    target_center_mm: target.center_mm.map(v => +v.toFixed(2)),
    evacuation_direction: direction,
    direction_sign: { dx: sx, dy: sy },
    max_moves: AI_PLAN_MAX_MOVES,
    max_axis_shift_mm: AI_PLAN_MAX_SHIFT_MM,
    forbidden_radius_mm: +forbiddenRadius.toFixed(2),
    candidates,
    forbidden: [
      '只移 candidates 里的器件, 其余器件一律不动',
      `最多移 ${AI_PLAN_MAX_MOVES} 个, 单轴不超过 ${AI_PLAN_MAX_SHIFT_MM}mm`,
      '每个移位必须让器件离主热点更远, 不许朝热点或横穿热点',
      `移后不许落进任一热点格 ${forbiddenRadius.toFixed(1)}mm 半径内`,
      '不许所有器件用同一个移位向量堆到一处, 按 stagger_hint_mm 错开距离',
      '不许移 locked 器件, 不许移出板, 不许反着 evacuation_direction 大移',
    ],
  };
  // 预览校准 (2026-12-30 反复测: 宽范围让模型自由选, Grok/qwen 在多块板上
  // p 越改越低; 本地贪心模拟在候选范围内选 p 涨的移位集, 再把范围收窄到
  // 模拟最优附近让模型定具体值。模拟用同一 predict, 不是布通保证。)
  if (typeof predictFn === 'function' && candidates.length) {
    try {
      const pBefore = predictFn(board, model).p_fast_success;
      const fracs = (board.pins || []).length > 2000 ? [0, 1] : [0, 0.5, 1];
      const options = candidates.map(c => {
        const vals = new Map();
        for (const fx of fracs) for (const fy of fracs) {
          const dx = +(c.dx_mm_range[0] + fx * (c.dx_mm_range[1] - c.dx_mm_range[0])).toFixed(2);
          const dy = +(c.dy_mm_range[0] + fy * (c.dy_mm_range[1] - c.dy_mm_range[0])).toFixed(2);
          vals.set(dx + ',' + dy, { id: c.id, dx_mm: dx, dy_mm: dy });
        }
        vals.set('0,0', { id: c.id, dx_mm: 0, dy_mm: 0 });
        return [...vals.values()];
      });
      const cache = new Map();
      const evaluatedSets = []; // 中心分涨过的移位集, 供稳健验收挑终选
      const centerScore = moves => {
        const nz = moves.filter(m => m.dx_mm || m.dy_mm);
        if (!nz.length) return pBefore;
        const key = nz.map(m => m.id + ':' + m.dx_mm + ',' + m.dy_mm).join('|');
        if (cache.has(key)) return cache.get(key);
        const val = validateAiMoves(board, nz, plan);
        let p = -1;
        if (val.applied.length === nz.length)
          p = predictFn(applyMovesToBoard(board, val.applied), model).p_fast_success;
        cache.set(key, p);
        if (p > pBefore) evaluatedSets.push({ moves: nz, p });
        return p;
      };
      // 稳健分: 树桩阈值尖, 模拟最优点挪 0.2mm p 就掉 (HiFi 实测 0.400->0.204)。
      // 模型在范围内自选具体值, 计划须在邻域扰动下仍涨才算校准成功。
      const score = moves => {
        let worst = centerScore(moves);
        if (worst < 0) return worst;
        for (let i = 0; i < moves.length; i++) {
          if (!moves[i].dx_mm && !moves[i].dy_mm) continue;
          for (const [ddx, ddy] of [[0.4, 0], [-0.4, 0], [0, 0.4], [0, -0.4]]) {
            const trial = moves.slice();
            trial[i] = { ...moves[i], dx_mm: +(moves[i].dx_mm + ddx).toFixed(2),
                         dy_mm: +(moves[i].dy_mm + ddy).toFixed(2) };
            const p = centerScore(trial);
            if (p >= 0 && p < worst) worst = p;
          }
        }
        return worst;
      };
      const starts = [
        candidates.map(c => ({ id: c.id,
          dx_mm: +((c.dx_mm_range[0] + c.dx_mm_range[1]) / 2).toFixed(2),
          dy_mm: +((c.dy_mm_range[0] + c.dy_mm_range[1]) / 2).toFixed(2) })),
        candidates.map(c => ({ id: c.id, dx_mm: 0, dy_mm: 0 })),
      ];
      // 单移扫描: 贪心路径未必经过好的单移集 (HiFi JP2 单移即涨)
      for (let i = 0; i < candidates.length; i++)
        for (const opt of options[i]) centerScore([opt]);
      let best = null;
      for (const start of starts) {
        if (cache.size > 500) break; // 模拟预算: 防大板搜索冻结 EDA
        let cur = start.map(m => ({ ...m })), curP = centerScore(cur);
        for (let pass = 0; pass < 2 && cache.size <= 500; pass++) {
          let improved = false;
          for (let i = 0; i < cur.length; i++) {
            for (const opt of options[i]) {
              const trial = cur.slice(); trial[i] = opt;
              const p = centerScore(trial);
              if (p > curP + 1e-9) { cur = trial; curP = p; improved = true; }
            }
          }
          if (!improved) break;
        }
        if (!best || curP > best.p) best = { moves: cur, p: curP };
      }
      // 稳健验收终选: 全集 + 各单移子集, 取扰动下仍涨的最好者
      // 中心分贪心会爬到尖峰 (扰动即掉), 终选从所有涨过的集合里挑:
      // 按中心分排序, 同器件集只留最好一个, 最多验 15 个的稳健分。
      const seen = new Set(); const finalists = [];
      for (const e of evaluatedSets.slice().sort((a, b) => b.p - a.p)) {
        const k = e.moves.map(m => m.id).sort().join(',');
        if (seen.has(k)) continue;
        seen.add(k); finalists.push(e.moves);
        if (finalists.length >= 15) break;
      }
      if (!finalists.length) finalists.push(best.moves);
      let robustBest = null;
      for (const f of finalists) {
        const rp = score(f);
        if (!robustBest || rp > robustBest.p) robustBest = { moves: f, p: rp };
      }
      best = robustBest;
      plan.preview_search = { p_before: +pBefore.toFixed(3),
        p_best_simulated: +best.p.toFixed(3), evaluated: cache.size, robust: true };
      if (best.p > pBefore + 0.005) {
        const chosen = best.moves.filter(m => m.dx_mm || m.dy_mm);
        const byId = new Map(chosen.map(m => [m.id, m]));
        plan.candidates = candidates.filter(c => byId.has(c.id)).map(c => {
          const m = byId.get(c.id);
          const narrow = (v, r) => [+Math.max(r[0], v - 0.4).toFixed(2),
                                     +Math.min(r[1], v + 0.4).toFixed(2)];
          return { ...c, dx_mm_range: narrow(m.dx_mm, c.dx_mm_range),
                   dy_mm_range: narrow(m.dy_mm, c.dy_mm_range),
                   stagger_hint_mm: +Math.hypot(m.dx_mm, m.dy_mm).toFixed(1),
                   simulated_move_mm: [m.dx_mm, m.dy_mm] };
        });
        plan.max_moves = plan.candidates.length;
        plan.preview = { p_before: +pBefore.toFixed(3), p_after_simulated: +best.p.toFixed(3),
          moves: chosen };
        plan.note = '疏散范围经本地模拟校准: 按下面范围移, 模拟 p 上涨; 仍以写回后复检为准。';
      }
    } catch (e) { plan.preview_error = String(e && e.message || e); }
  }
  return plan;
}
function buildAiPrompt(board, annotation, givenPlan) {
  // B 版结构 (Grok 多版对比最优, HiFi p 0.258->0.379): 明文点名候选器件 +
  // 明确方向幅度 + 禁区, 方向按本板疏散计划算; 不加输出前自检清单 (C 版实测
  // 两模型都改差). 之前整包 JSON 疏散计划的 F 版只勉强涨, 改明文分段.
  const ext = boardExtentMm(board);
  const compNets = {};
  for (const pin of board.pins || [])
    if (pin.net) (compNets[String(pin.comp)] = compNets[String(pin.comp)] || new Set()).add(pin.net);
  const components = {};
  for (const c of board.components) components[c.designator || String(c.id)] = {
    id: String(c.id),
    xy_mm: [+(c.x / 1000).toFixed(1), +(c.y / 1000).toFixed(1)],
    nets: [...(compNets[String(c.id)] || [])].sort(),
    ...(c.locked ? { locked: true } : {}),
  };
  const findings = (annotation.findings || []).map(f => ({
    id: f.id, severity: f.severity, kind: f.kind, detail: f.detail, action: f.action,
    ...(f.cell_mm ? { cell_mm: f.cell_mm, components: f.components, nets: f.nets } : {}),
  }));
  const plan = givenPlan || buildEvacuationPlan(board, annotation);
  const fmt = v => (+v).toFixed(1);
  const rangeText = r => `${fmt(r[0])}..${fmt(r[1])}`;
  const candidateLines = plan.candidates.map(c =>
    `- ${c.designator || c.id} (id ${c.id}, 现 ${c.from_mm}mm, 离热点 ${c.distance_to_hotspot_mm}mm): ` +
    `dx ${rangeText(c.dx_mm_range)}mm, dy ${rangeText(c.dy_mm_range)}mm, 错开参考 ${c.stagger_hint_mm}mm`);
  const quadrantText = plan.quadrant_pin_counts
    .map(q => `${q.name} ${q.pins} 焊盘`).join(', ');
  return [
    '你是画板 AI, 正在和 pRoute 质检层闭环改一块 PCB: pRoute 标注, 你移位, pRoute 复检布通概率 p。只提器件移位。',
    `板框 mm: x ${fmt(ext.x0)}..${fmt(ext.x1)}, y ${fmt(ext.y0)}..${fmt(ext.y1)}, ` +
    `${board.components.length} 器件, ${board.layers || 2} 铜层。坐标 +x 向右, +y 向上, locked 器件不许移。`,
    '当前质检标注: ' + JSON.stringify({
      p_fast_success: annotation.p_fast_success, conformal_set: annotation.conformal_set,
      verdict: annotation.verdict, findings }),
    `各象限焊盘数 (越少越空): ${quadrantText}。`,
    '器件表 (位号: id/当前坐标/所连网络): ' + JSON.stringify(components),
    `pRoute 具体疏散指令 (方向按本板热点和空区算): 主热点 [${plan.primary_hotspot_mm}]mm。` +
    `只移热点邻近 ${plan.candidates.length} 个器件 ` +
    plan.candidates.map(c => c.designator || c.id).join('/') +
    `, 朝${plan.emptiest_quadrant}中心 [${plan.target_center_mm}]mm 方向摊开 (${plan.evacuation_direction}), ` +
    (plan.preview ? `下面范围经本地模拟校准 (模拟 p ${plan.preview.p_before} -> ${plan.preview.p_after_simulated}), ` +
    '每个器件的 dx/dy 必须落在范围内并靠近范围中心, 不要贴边, ' :
    '每个器件的 dx/dy 必须落在下面给它的范围内, 主方向幅度 2-6mm、次方向 0-5mm, ') +
    '几个器件彼此摊开不要同向同量, 按错开参考拉开距离。\n' + candidateLines.join('\n'),
    '其余器件不要动。禁止: 移指令外器件、移 ' + (plan.max_moves + 1) + ' 个以上、' +
    `反着疏散方向大移、单轴超过 ${plan.max_axis_shift_mm}mm、全板摊开、` +
    `移后落进任一热点 ${plan.forbidden_radius_mm}mm 半径内、移后离主热点不更远、` +
    '所有器件用同一个移位向量堆到一处。',
    '改法要求: 疏散热点, 相连器件别拉太远, 拥挤区往空旷处摊开, 不推到板边, 不互相重叠。目标复检 p 上涨。',
    `只输出 JSON 数组, 最多 ${plan.max_moves} 个元素, ` +
    '元素 {"id":"器件id","dx_mm":1.5,"dy_mm":-2.0}, 移后器件中心仍在板内。不要解释, 不要 markdown。',
  ].join('\n');
}
function parseAiMoves(text) {
  const s = String(text || '').trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, '');
  let parsed = null;
  try { parsed = JSON.parse(s); } catch (e) { /* 下面从正文里抠数组/对象 */ }
  if (parsed == null) {
    const m = s.match(/\[[\s\S]*\]/) || s.match(/\{[\s\S]*\}/);
    if (!m) throw new Error('模型没返回可解析的移位 JSON');
    try { parsed = JSON.parse(m[0]); } catch (e) { throw new Error('模型返回的移位 JSON 解析失败'); }
  }
  const moves = Array.isArray(parsed) ? parsed : parsed.moves;
  if (!Array.isArray(moves)) throw new Error('模型返回里没有移位数组');
  return moves;
}
function validateAiMoves(board, moves, plan) {
  const ext = boardExtentMm(board);
  const byId = new Map(board.components.map(c => [String(c.id), c]));
  const byDesignator = new Map();
  for (const c of board.components) {
    if (!c.designator) continue;
    if (!byDesignator.has(c.designator)) byDesignator.set(c.designator, []);
    byDesignator.get(c.designator).push(c);
  }
  const applied = [], rejected = [], seen = new Set();
  const candidateIds = plan && Array.isArray(plan.candidates)
    ? new Set(plan.candidates.map(c => String(c.id))) : null;
  const maxMoves = plan ? Math.min(AI_MAX_MOVES, plan.max_moves || AI_PLAN_MAX_MOVES) : AI_MAX_MOVES;
  const maxShift = plan ? Math.min(AI_MAX_SHIFT_MM, plan.max_axis_shift_mm || AI_PLAN_MAX_SHIFT_MM)
    : AI_MAX_SHIFT_MM;
  const clamp = v => Math.max(-maxShift, Math.min(maxShift, v));
  for (const m of (Array.isArray(moves) ? moves : []).slice(0, AI_MAX_MOVES * 2)) {
    if (applied.length >= maxMoves) { rejected.push({ move: m, why: `超过最多 ${maxMoves} 个` }); continue; }
    const key = String((m && (m.id ?? m.comp ?? m.designator)) || '');
    let comp = byId.get(key);
    if (!comp && byDesignator.has(key)) {
      const list = byDesignator.get(key);
      if (list.length === 1) comp = list[0];
      else { rejected.push({ move: m, why: '位号不唯一: ' + key }); continue; }
    }
    if (!comp) { rejected.push({ move: m, why: '未知器件: ' + key }); continue; }
    if (seen.has(String(comp.id))) { rejected.push({ move: m, why: '重复移同一器件' }); continue; }
    if (comp.locked) { rejected.push({ move: m, why: '器件已锁定' }); continue; }
    const dx = Number(m.dx_mm), dy = Number(m.dy_mm);
    if (!Number.isFinite(dx) || !Number.isFinite(dy)) { rejected.push({ move: m, why: 'dx_mm/dy_mm 不是数字' }); continue; }
    const cdx = clamp(dx), cdy = clamp(dy);
    if (cdx === 0 && cdy === 0) { rejected.push({ move: m, why: '移位为零' }); continue; }
    const nx = comp.x / 1000 + cdx, ny = comp.y / 1000 + cdy;
    if (nx < ext.x0 || nx > ext.x1 || ny < ext.y0 || ny > ext.y1) {
      rejected.push({ move: m, why: '移后出板' }); continue;
    }
    if (plan) {
      if (candidateIds && !candidateIds.has(String(comp.id))) {
        rejected.push({ move: m, why: '不在疏散候选里: ' + (comp.designator || comp.id) }); continue;
      }
      const cand = (plan.candidates || []).find(c => String(c.id) === String(comp.id));
      if (cand && (cdx < cand.dx_mm_range[0] - 1e-9 || cdx > cand.dx_mm_range[1] + 1e-9 ||
                   cdy < cand.dy_mm_range[0] - 1e-9 || cdy > cand.dy_mm_range[1] + 1e-9)) {
        rejected.push({ move: m, why: '移位超出疏散方向范围: ' + (comp.designator || comp.id) }); continue;
      }
      const hp = plan.primary_hotspot_mm || [];
      if (!(hp.length >= 2 && Number.isFinite(+hp[0]) && Number.isFinite(+hp[1]))) {
        rejected.push({ move: m, why: '疏散计划主热点坐标无效' }); continue;
      }
      if (hp.length >= 2) {
        const beforeD = Math.hypot(comp.x / 1000 - hp[0], comp.y / 1000 - hp[1]);
        const afterD = Math.hypot(nx - hp[0], ny - hp[1]);
        if (afterD <= beforeD + 0.25) {
          rejected.push({ move: m, why: '没离主热点更远: ' + (comp.designator || comp.id) }); continue;
        }
      }
      const inForbidden = (plan.hotspots || []).some(h => h.cell_mm &&
        Number.isFinite(+h.cell_mm[0]) && Number.isFinite(+h.cell_mm[1]) &&
        Math.hypot(nx - h.cell_mm[0], ny - h.cell_mm[1]) < (plan.forbidden_radius_mm || 0));
      if (inForbidden) {
        rejected.push({ move: m, why: '移后落进热点禁区: ' + (comp.designator || comp.id) }); continue;
      }
      if (applied.some(a => Math.abs(a.dx_mm - cdx) < 0.25 && Math.abs(a.dy_mm - cdy) < 0.25)) {
        rejected.push({ move: m, why: '移位向量与已接受移位相同, 没错开: ' + (comp.designator || comp.id) }); continue;
      }
    }
    seen.add(String(comp.id));
    applied.push({ id: String(comp.id), designator: comp.designator || '',
      dx_mm: +cdx.toFixed(3), dy_mm: +cdy.toFixed(3),
      from_mm: [+(comp.x / 1000).toFixed(6), +(comp.y / 1000).toFixed(6)],
      to_mm: [+nx.toFixed(6), +ny.toFixed(6)],
      clamped: cdx !== dx || cdy !== dy });
  }
  return { applied, rejected };
}
function applyMovesToBoard(board, applied) {
  const shift = new Map(applied.map(m => [m.id, [m.dx_mm * 1000, m.dy_mm * 1000]]));
  const components = board.components.map(c => {
    const d = shift.get(String(c.id));
    return d ? { ...c, x: c.x + d[0], y: c.y + d[1] } : { ...c };
  });
  const pins = board.pins.map(p => {
    const d = shift.get(String(p.comp));
    return d ? { ...p, x: p.x + d[0], y: p.y + d[1] } : { ...p };
  });
  // nets 成员坐标同步平移: 按原焊盘坐标逐个消费匹配, 保住一焊盘多网的成员表
  let nets = board.nets;
  if (nets) {
    const pool = board.pins.map((p, i) => ({ x: p.x, y: p.y, d: shift.get(String(p.comp)), used: false, i }));
    nets = {};
    for (const [name, members] of Object.entries(board.nets)) {
      nets[name] = members.map(([x, y]) => {
        const hit = pool.find(q => !q.used && Math.abs(q.x - x) < 1e-6 && Math.abs(q.y - y) < 1e-6);
        if (!hit) return [x, y];
        hit.used = true;
        return hit.d ? [x + hit.d[0], y + hit.d[1]] : [x, y];
      });
    }
  }
  return { ...board, components, pins, nets };
}

// thinking 参数各家写法不一: DeepSeek/腾讯/小米认 {"type":"disabled"},
// 用户在高级参数里写 "disabled" 或 false 也统一成这个形状再发.
function normalizeThinking(extra) {
  if (!extra || !('thinking' in extra)) return extra;
  const out = { ...extra };
  const t = out.thinking;
  if (typeof t === 'string') out.thinking = { type: t };
  else if (t === false) out.thinking = { type: 'disabled' };
  else if (t === true) out.thinking = { type: 'enabled' };
  return out;
}
function thinkingDisabled(extra) {
  const t = extra && extra.thinking;
  return t === 'disabled' || t === false || !!(t && t.type === 'disabled');
}
function buildChatPayload(cfg, prompt, opts) {
  const extra = normalizeThinking({ ...(cfg.extraBody || {}) });
  if (opts && opts.disableThinking) extra.thinking = { type: 'disabled' };
  const payload = {
    model: cfg.model,
    messages: [
      { role: 'system', content: '你只输出 JSON 数组，不解释。' },
      { role: 'user', content: prompt },
    ],
    // 推理模型思考也算进 max_tokens, 2000 容易全耗在思考上没正文; 上限不等于实际计费
    temperature: 0.2, max_tokens: 8000,
    ...extra,
  };
  if (opts && opts.disableThinking && !(payload.max_tokens >= 8000)) payload.max_tokens = 8000;
  // extraBody 不许覆盖模型与消息, 防误配把 key/提示词换掉
  payload.model = cfg.model;
  payload.messages = [
    { role: 'system', content: '你只输出 JSON 数组，不解释。' },
    { role: 'user', content: prompt },
  ];
  return payload;
}
async function postChat(edaObj, cfg, payload, deps) {
  const url = chatCompletionsUrl(cfg.baseUrl);
  const headers = { 'Content-Type': 'application/json', Authorization: 'Bearer ' + cfg.apiKey };
  let response;
  try {
    if (deps && typeof deps.request === 'function')
      response = await deps.request(url, 'POST', JSON.stringify(payload), { headers });
    else if (edaObj && edaObj.sys_ClientUrl && typeof edaObj.sys_ClientUrl.request === 'function')
      response = await edaObj.sys_ClientUrl.request(url, 'POST', JSON.stringify(payload), { headers });
    else if (typeof fetch === 'function')
      response = await fetch(url, { method: 'POST', headers, body: JSON.stringify(payload) });
    else throw new Error('当前环境没有可用的外部请求 API (sys_ClientUrl)');
  } catch (e) {
    throw new Error('调用模型失败: ' + redactSecret(e && e.message || e, cfg.apiKey) +
      '。查 API 地址、扩展外部交互权限是否开启、服务端是否允许 CORS。');
  }
  const text = typeof response.text === 'function' ? await response.text() : String(response || '');
  const status = response.status || 200;
  if (status < 200 || status >= 300)
    throw new Error(`模型接口 HTTP ${status}: ` + redactSecret(text.slice(0, 300), cfg.apiKey));
  let data;
  try { data = JSON.parse(text); } catch (e) { throw new Error('模型接口返回的不是 JSON'); }
  const choice = data.choices && data.choices[0];
  const msg = (choice && choice.message) || {};
  return {
    content: typeof msg.content === 'string' ? msg.content : '',
    reasoning: typeof msg.reasoning_content === 'string' ? msg.reasoning_content : '',
    finishReason: choice && choice.finish_reason || '',
    usage: data.usage || null, model: data.model || cfg.model,
  };
}
async function callAiModel(edaObj, config, prompt, deps) {
  const cfg = normalizeAiConfig(config);
  const problems = aiConfigProblems(cfg);
  if (problems.length) throw new Error(problems.join('；'));
  const first = await postChat(edaObj, cfg, buildChatPayload(cfg, prompt), deps);
  if (first.content.trim())
    return { content: first.content, usage: first.usage, model: first.model, attempts: 1 };
  // 正文为空: 多半推理把额度耗在思考上 (实机 DeepSeek 经中转即如此).
  // 没关过思考就自动关了重试一次, 不用用户自己去填高级参数.
  if (thinkingDisabled(cfg.extraBody))
    throw new Error('模型没返回文本内容 (已关思考, finish_reason=' + (first.finishReason || '?') +
      ')。换个模型再试。');
  if (deps && typeof deps.onProgress === 'function') {
    try { await deps.onProgress('retrying'); } catch (e) { /* 进度显示失败不挡重试 */ }
  }
  const second = await postChat(edaObj, cfg, buildChatPayload(cfg, prompt, { disableThinking: true }), deps);
  if (!second.content.trim())
    throw new Error('模型没返回文本内容 (关思考重试后仍为空, finish_reason=' +
      (second.finishReason || first.finishReason || '?') + ')。换个模型再试。');
  return { content: second.content, usage: second.usage, model: second.model,
           attempts: 2, thinkingDisabledRetry: true };
}

if (typeof module !== 'undefined') module.exports = {
  AI_CONFIG_KEY, AI_MAX_MOVES, AI_MAX_SHIFT_MM, AI_PLAN_MAX_MOVES, AI_PLAN_MAX_SHIFT_MM,
  normalizeAiConfig, aiConfigProblems, chatCompletionsUrl, redactSecret,
  buildEvacuationPlan, buildAiPrompt, parseAiMoves, validateAiMoves, applyMovesToBoard, callAiModel,
  normalizeThinking, thinkingDisabled, buildChatPayload,
};

// pRoute 嘉立创EDA专业版扩展入口. PCB 页菜单「pRoute 布线前预测」点开跑.
// 读当前 PCB: 器件/焊盘(坐标+网络)/板框(layer 11)/铜层数, 预测纯本地计算,
// 不联网不写板. 可选 AI 改布局 (src/ai.js): 用户自填 key 才联网调模型,
// 移位经校验和用户确认后才写回, 写后复检; 没填 key 原功能不变.
// API 依据 prodocs.lceda.cn 扩展 API (BETA): pcb_PrimitiveComponent.getAll /
// getAllPinsByPrimitiveId, pcb_PrimitivePolyline.getAll('',11),
// getState_Polygon().getSource(), sys_Dialog.showInformationMessage,
// sys_IFrame.openIFrame, sys_Storage.setExtensionUserConfig.
'use strict';
const MIL = 25.4; // mil -> um

function state(obj, name) {
  const fn = obj && obj['getState_' + name];
  try { return typeof fn === 'function' ? fn.call(obj) : undefined; } catch (e) { return undefined; }
}
function polygonPoints(source) {
  // source: [x,y,'L',x,y,...] / ['R',x,y,w,h,ang,corner] / ['CIRCLE',cx,cy,r] 命令式数组 (mil)
  const pts = []; if (!Array.isArray(source)) return pts;
  let i = 0;
  const nums = k => { const o = []; while (i < source.length && o.length < k && typeof source[i] === 'number') o.push(source[i++]); return o; };
  while (i < source.length) {
    const tok = source[i];
    if (typeof tok === 'number') { const v = nums(2); if (v.length === 2) pts.push(v); }
    else if (tok === 'R') { i++; const v = nums(6); if (v.length >= 4) { const [x, y, w, h] = v; pts.push([x, y], [x + w, y], [x + w, y - h], [x, y - h]); } }
    else if (tok === 'CIRCLE') { i++; const v = nums(3); if (v.length >= 2) pts.push([v[0], v[1]]); }
    else if (tok === 'ARC') { i++; const v = nums(3); if (v.length === 3) pts.push([v[1], v[2]]); }
    else { i++; const v = nums(2); if (v.length === 2) pts.push(v); }
  }
  return pts.map(([x, y]) => [x * MIL, y * MIL]);
}

async function collectBoard(eda) {
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  if (!comps || !comps.length) throw new Error('当前 PCB 没有器件: 先打开 PCB 页并导入/放置器件再跑预测');
  const components = [], pins = [], nets = {};
  for (const c of comps) {
    const id = String(state(c, 'PrimitiveId'));
    components.push({ id, x: (state(c, 'X') || 0) * MIL, y: (state(c, 'Y') || 0) * MIL,
                      rot: state(c, 'Rotation') || 0, layer: state(c, 'Layer') || 1,
                      locked: !!state(c, 'PrimitiveLock'),
                      designator: String(state(c, 'Designator') || state(c, 'Name') || '') });
    let pads = [];
    try { pads = (typeof c.getAllPins === 'function' ? await c.getAllPins()
                 : await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(id)) || []; } catch (e) { pads = []; }
    pads.forEach((pad, idx) => {
      const x = state(pad, 'X'), y = state(pad, 'Y');
      if (typeof x !== 'number' || typeof y !== 'number') return;
      const net = state(pad, 'Net') || '';
      const num = String(state(pad, 'PadNumber') ?? state(pad, 'Number') ?? idx + 1);
      pins.push({ comp: id, num, x: x * MIL, y: y * MIL, net });
      if (net) (nets[net] = nets[net] || []).push([x * MIL, y * MIL]);
    });
  }
  if (!pins.length) throw new Error('读不到焊盘坐标: 扩展 API 为 BETA, 请确认 EDA 版本并反馈');
  let boundary = [];
  try {
    const outlines = await eda.pcb_PrimitivePolyline.getAll('', 11);
    for (const o of outlines || []) {
      const poly = state(o, 'Polygon');
      const src = poly && typeof poly.getSource === 'function' ? poly.getSource() : poly;
      boundary = boundary.concat(polygonPoints(src));
    }
  } catch (e) { /* 无板框时 predict 用焊盘包围盒 */ }
  let layers = 2;
  try {
    const all = await eda.pcb_Layer.getAllLayers();
    const copper = (all || []).filter(l => {
      const t = String(state(l, 'LayerType') ?? l.layerType ?? l.type ?? '');
      return /TOP|BOTTOM|INNER/i.test(t);
    }).length;
    if (copper >= 2) layers = copper;
  } catch (e) { /* 默认 2 层, 与训练集主体一致 */ }
  const rules = {};
  try { // 规则 API 随版本变, 尽力而为, 读不到明标 unknown(不编造)
    const drc = eda.pcb_Drc || eda.pcb_Rule || eda.pcb_DesignRule;
    const cfg = drc && (drc.getConfig ? await drc.getConfig()
      : drc.getAllRules ? await drc.getAllRules() : null);
    const flat = JSON.stringify(cfg || {});
    const grab = re => { const m = flat.match(re); return m ? parseFloat(m[1]) : undefined; };
    const w = grab(/"(?:trackWidth|width|lineWidth)"\s*:\s*([\d.]+)/i);
    const c = grab(/"(?:clearance|spacing)"\s*:\s*([\d.]+)/i);
    if (w) rules.width_um = w * MIL; if (c) rules.clearance_um = c * MIL;
  } catch (e) { /* 规则未知, predict 明标 */ }
  return { layers, boundary, components, pins, nets, rules, keepouts: [] };
}

function formatResult(r) {
  // 打包后 oodReasonText 与本文件同脚本; Node 测试时从 predict.js 取
  const oodText = (typeof oodReasonText !== 'undefined') ? oodReasonText : require('./predict.js').oodReasonText;
  return [
    `快速档布通概率 p = ${r.p_fast_success.toFixed(3)}  (置信度 ${r.confidence_0_100.toFixed(1)}/100)`,
    `共形预测集 ${r.conformal_set} (q=0.6879, 名义 90%, 千板 test231 覆盖 0.883, 重复中位 0.897)`,
    r.ood && r.ood.ood ? `OOD 弃权: ${oodText(r.ood)}` : `OOD 检查通过 (score ${r.ood ? r.ood.score : '?'})`,
    r.rule_features && r.rule_features.rule_caution ? `规则: ${r.rule_features.rule_caution}` : `规则 pitch ${r.rule_features ? r.rule_features.rule_pitch_mm : '?'}mm`,
    `triage: ${r.triage_advice}`,
    `器件 ${r.components} / 焊盘 ${r.pins} / 铜层 ${r.layers}`,
    `拥塞热点约 (${(r.hotspot.x / 1000).toFixed(1)}mm, ${(r.hotspot.y / 1000).toFixed(1)}mm), RUDY ${r.hotspot.rudy.toFixed(2)} / 容量 ${r.cap.toFixed(2)}`,
    '',
    '口径: 44 结构特征 GBM, 千板版 train462 拟合, test231 AUC 0.851 (A档0.828)。器件级着色未校准, 只标热点。',
    '预测不准时系统弃权 ({0,1}), 不硬报。',
  ].join('\n');
}

async function runPredict(eda, predictFn, model) {
  const board = await collectBoard(eda);
  const r = predictFn(board, model);
  try {
    await eda.sys_Storage.setExtensionUserConfig('proute_last_result', JSON.stringify({
      p: r.p_fast_success, set: r.conformal_set, advice: r.triage_advice,
      components: r.components, pins: r.pins, layers: r.layers,
      hotspot: r.hotspot, cap: r.cap, rudy64: r.rudy64, ood: r.ood, rule_features: r.rule_features,
      extent: r.extent, boundary: (board.boundary && board.boundary.length >= 3) ? board.boundary : r.boundary_effective,
      pins_xy: board.pins.filter((_, i) => i % Math.ceil(board.pins.length / 2000 || 1) === 0).map(q => [q.x, q.y]),
      // 热图器件框垫底: 焊盘包围盒近似器件范围 (与 devdens 同口径), 位号读不到留空不编造
      comp_boxes: board.components.map(c => {
        const ps = board.pins.filter(q => q.comp === c.id);
        if (!ps.length) return null;
        const xs = ps.map(q => q.x), ys = ps.map(q => q.y);
        const pad = 400; // um, 框略大于焊盘群
        return { label: c.designator || '', x0: Math.min(...xs) - pad, x1: Math.max(...xs) + pad,
                 y0: Math.min(...ys) - pad, y1: Math.max(...ys) + pad };
      }).filter(Boolean),
    }));
    const opened = await eda.sys_IFrame.openIFrame('/iframe/index.html', 540, 640, 'proute-result', { title: 'pRoute 布线前预测' });
    if (!opened) throw new Error('iframe 未打开');
  } catch (e) {
    eda.sys_Dialog.showInformationMessage(formatResult(r), 'pRoute 布线前预测');
  }
  return r;
}

// ---- 可选 AI 改布局: 自填 key -> 模型提移位 -> 校验 -> 用户确认 -> 写回 -> 复检 ----
function aiModule() {
  // 打包后 ai.js 与本文件同脚本 (全局函数); Node 测试时 require
  if (typeof normalizeAiConfig !== 'undefined') return {
    AI_CONFIG_KEY, normalizeAiConfig, aiConfigProblems, buildEvacuationPlan, buildAiPrompt,
    parseAiMoves, validateAiMoves, applyMovesToBoard, callAiModel };
  return require('./ai.js');
}
async function loadAiConfig(edaObj, ai) {
  let raw = null;
  try { raw = await edaObj.sys_Storage.getExtensionUserConfig(ai.AI_CONFIG_KEY); } catch (e) { raw = null; }
  return ai.normalizeAiConfig(raw);
}
function confirmDialog(edaObj, content, title) {
  return new Promise(resolve => {
    const dlg = edaObj && edaObj.sys_Dialog;
    if (!dlg || typeof dlg.showConfirmationMessage !== 'function') return resolve(false);
    let settled = false;
    try {
      dlg.showConfirmationMessage(content, title, '应用移位', '取消', clicked => {
        if (!settled) { settled = true; resolve(!!clicked); }
      });
    } catch (e) { resolve(false); }
  });
}
async function applyMovesInEda(edaObj, applied) {
  const api = edaObj && edaObj.pcb_PrimitiveComponent;
  if (!api || typeof api.modify !== 'function')
    throw new Error('当前 EDA 版本没有 pcb_PrimitiveComponent.modify, 没法写回移位');
  const done = [];
  try {
    for (const m of applied) {
      const ret = await api.modify(m.id, { x: m.to_mm[0] * 1000 / MIL, y: m.to_mm[1] * 1000 / MIL });
      if (ret === undefined || ret === null) throw new Error('modify 没返回器件: ' + (m.designator || m.id));
      done.push(m);
    }
  } catch (e) {
    // 中途失败尽力回滚已移器件, 回滚结果如实报
    const rollbackFailed = [];
    for (const m of done) {
      try { await api.modify(m.id, { x: m.from_mm[0] * 1000 / MIL, y: m.from_mm[1] * 1000 / MIL }); }
      catch (e2) { rollbackFailed.push(m.designator || m.id); }
    }
    throw new Error(String(e && e.message || e) +
      (done.length ? `; 已回滚 ${done.length - rollbackFailed.length}/${done.length} 个` +
        (rollbackFailed.length ? `, 回滚失败: ${rollbackFailed.join(',')}` : '') : ''));
  }
  return done;
}
async function runAiRevise(edaObj, predictFn, model, qc, deps) {
  const ai = (deps && deps.ai) || aiModule();
  const progress = async stage => {
    if (deps && typeof deps.onProgress === 'function') {
      try { await deps.onProgress(stage); } catch (e) { /* 进度显示失败不挡主流程 */ }
    }
  };
  const cfg = (deps && deps.config) ? ai.normalizeAiConfig(deps.config) : await loadAiConfig(edaObj, ai);
  const problems = ai.aiConfigProblems(cfg);
  if (problems.length) return { status: 'no_config', problems };
  await progress('reading');
  const board = await collectBoard(edaObj);
  await progress('annotating');
  const before = predictFn(board, model);
  const ann = qc.qcAnnotate(board, before);
  await progress('calibrating');
  const plan = ai.buildEvacuationPlan(board, ann, predictFn, model);
  const prompt = ai.buildAiPrompt(board, ann, plan);
  await progress('requesting');
  const reply = await ai.callAiModel(edaObj, cfg, prompt,
    { ...(deps || {}), onProgress: progress });
  await progress('validating');
  const proposed = ai.parseAiMoves(reply.content);
  const { applied, rejected } = ai.validateAiMoves(board, proposed, plan);
  if (!applied.length) return { status: 'no_moves', before: ann, plan, proposed: proposed.length, rejected,
                                 model: reply.model, usage: reply.usage };
  const preview = predictFn(ai.applyMovesToBoard(board, applied), model);
  const lines = applied.map(m =>
    `${m.designator || m.id}: dx ${m.dx_mm}mm, dy ${m.dy_mm}mm` + (m.clamped ? ' (已钳制)' : ''));
  const confirmText = [
    `模型 ${reply.model} 提了 ${applied.length} 个移位${rejected.length ? `, ${rejected.length} 个被校验拦下` : ''}:`,
    `疏散: 主热点 ${plan.primary_hotspot_mm}mm 朝${plan.emptiest_quadrant} ${plan.evacuation_direction}, 只移候选器件`,
    ...lines, '',
    `p ${ann.p_fast_success.toFixed(3)} -> 预览 ${preview.p_fast_success.toFixed(3)} (模拟, 写回后实读复检为准)`,
    ann.verdict === 'abstain' ? '当前判定弃权, p 只作参考。' : '',
    '应用前建议先保存工程。应用后可在 EDA 里撤销。',
  ].filter(Boolean).join('\n');
  await progress('confirming');
  const confirmed = deps && typeof deps.confirm === 'function'
    ? await deps.confirm(confirmText) : await confirmDialog(edaObj, confirmText, 'pRoute AI 改布局');
  if (!confirmed) return { status: 'cancelled', before: ann, plan, applied, rejected,
                            p_preview: preview.p_fast_success, model: reply.model, usage: reply.usage };
  await progress('applying');
  await applyMovesInEda(edaObj, applied);
  await progress('rechecking');
  const boardAfter = await collectBoard(edaObj);
  const after = predictFn(boardAfter, model);
  const recheck = qc.qcRecheck(ann, boardAfter, after);
  const result = { status: 'applied', before: ann, plan, applied, rejected,
                   p_preview: preview.p_fast_success, recheck,
                   model: reply.model, usage: reply.usage };
  try {
    await edaObj.sys_Storage.setExtensionUserConfig('proute_last_ai_result', JSON.stringify({
      status: result.status, model: result.model, applied, rejected_count: rejected.length,
      p_before: recheck.p_before, p_after: recheck.p_after, p_delta: recheck.p_delta,
      verdict_before: recheck.verdict_before, verdict_after: recheck.verdict_after }));
  } catch (e) { /* 存摘要失败不挡结果 */ }
  return result;
}
function formatAiResult(r) {
  if (r.status === 'no_config')
    return '还没配 API: ' + r.problems.join('；') + '。\n在菜单「pRoute -> API 设置」填自己的 key 后再跑。没配 key 时预测功能照常, 不联网。';
  if (r.status === 'no_moves')
    return `模型 ${r.model} 提了 ${r.proposed} 个移位, 全被校验拦下, 板子没动。\n` +
      r.rejected.map(x => '- ' + x.why).join('\n');
  if (r.status === 'cancelled') return '已取消, 板子没动。';
  const rc = r.recheck;
  return [
    `已应用 ${r.applied.length} 个移位${r.rejected.length ? `, 拦下 ${r.rejected.length} 个` : ''} (模型 ${r.model})`,
    ...r.applied.map(m => `${m.designator || m.id}: dx ${m.dx_mm}mm, dy ${m.dy_mm}mm`),
    `复检 p ${rc.p_before.toFixed(3)} -> ${rc.p_after.toFixed(3)} (${rc.p_delta >= 0 ? '+' : ''}${rc.p_delta.toFixed(3)}), ` +
    `判定 ${rc.verdict_before} -> ${rc.verdict_after}`,
    rc.findings_resolved.length ? '已消除: ' + rc.findings_resolved.join(', ') : '',
    rc.findings_new.length ? '新出现: ' + rc.findings_new.join(', ') : '',
    'p 是快速档布通概率估计, 不是布通保证。改动可在 EDA 里撤销。',
  ].filter(Boolean).join('\n');
}
// 加载弹窗: 点菜单立刻打开, 阶段经 sys_Storage 传给 iframe/loading.html 轮询显示.
// 确认弹窗前关掉加载窗 (免得挡确认), 确认后写回/复检再打开. 全程失败都不挡主流程.
function makeAiProgressUi(edaObj) {
  const ID = 'proute-ai-loading';
  const startedAt = Date.now();
  let open = false, modelName = '';
  const writeStage = async stage => {
    try {
      await edaObj.sys_Storage.setExtensionUserConfig('proute_ai_progress',
        JSON.stringify({ stage, model: modelName, startedAt, updatedAt: Date.now() }));
    } catch (e) { /* 写不进去弹窗按本地计时显示 */ }
  };
  const openWin = async () => {
    if (open) return;
    try {
      const ok = await edaObj.sys_IFrame.openIFrame('/iframe/loading.html', 420, 300, ID,
        { title: 'pRoute AI 改布局' });
      open = ok !== false;
    } catch (e) { open = false; }
  };
  const closeWin = async () => {
    if (!open) return;
    open = false;
    try { await edaObj.sys_IFrame.closeIFrame(ID); } catch (e) { /* 用户已手动关 */ }
  };
  return {
    async start(model) { modelName = model || ''; await writeStage('starting'); await openWin(); },
    async onProgress(stage) {
      if (stage === 'confirming') { await closeWin(); return; }
      await writeStage(stage);
      await openWin();
    },
    close: closeWin,
  };
}
async function prouteAiRevise() {
  const ui = makeAiProgressUi(eda);
  try {
    const qc = (typeof qcAnnotate !== 'undefined') ? { qcAnnotate, qcRecheck } : require('./qc.js');
    // 先读配置拿模型名给弹窗显示; 没配 key 也先出弹窗再转设置页, 不再点了没反应
    let modelName = '';
    try { modelName = (await loadAiConfig(eda, aiModule())).model; } catch (e) { /* 配置坏 runAiRevise 会报 */ }
    await ui.start(modelName);
    const r = await runAiRevise(eda, predict, MODEL, qc, { onProgress: ui.onProgress });
    await ui.close();
    if (r.status === 'no_config') {
      eda.sys_Dialog.showInformationMessage(formatAiResult(r), 'pRoute AI 改布局');
      await prouteApiSettings();
      return;
    }
    eda.sys_Dialog.showInformationMessage(formatAiResult(r), 'pRoute AI 改布局');
    if (r.status === 'applied') { try { await runPredict(eda, predict, MODEL); } catch (e) {} }
  } catch (e) {
    await ui.close();
    eda.sys_Dialog.showInformationMessage(String(e && e.message || e), 'pRoute AI 改布局');
  }
}
async function prouteApiSettings() {
  try {
    const opened = await eda.sys_IFrame.openIFrame('/iframe/settings.html', 480, 720, 'proute-api-settings',
      { title: 'pRoute API 设置' });
    if (!opened) throw new Error('设置窗口没打开');
  } catch (e) {
    eda.sys_Dialog.showInformationMessage(String(e && e.message || e), 'pRoute API 设置');
  }
}

async function proutePredict() {
  try { await runPredict(eda, predict, MODEL); }
  catch (e) { eda.sys_Dialog.showInformationMessage(String(e && e.message || e), 'pRoute 布线前预测'); }
}
function about() {
  eda.sys_Dialog.showInformationMessage(
    'pRoute: 布线前预测 PCB 可布通性, 给校准置信度, 不准时弃权。\n' +
    '在 PCB 页点菜单「pRoute 布线前预测」运行, 纯本地计算, 不联网, 不改板。\n' +
    '可选: 「API 设置」填自己的 key 后, 「AI 按标注改布局」调模型提移位, 确认后写回并复检。\n' +
    '仓库: github.com/haik-d/pRoute (#嘉立创EDA AI生态热身赛)', 'pRoute');
}
// 质检层 ExternalApi: 画板 AI/其他扩展/runApi 调用
//   await external.proute.annotate()      -> proute-qc/1 标注 JSON
//   await external.proute.recheck(prev)   -> 改后差分
// 依据 prodocs SYS_ExternalApi.register(namespace, apiName, callFn, help)
function registerQcApi(edaObj, predictFn, model, qc) {
  if (!edaObj || !edaObj.sys_ExternalApi || typeof edaObj.sys_ExternalApi.register !== 'function')
    return false;
  const annotate = async (opts) => {
    const board = await collectBoard(edaObj);
    return qc.qcAnnotate(board, predictFn(board, model), opts);
  };
  edaObj.sys_ExternalApi.register('proute', 'annotate', annotate, {
    title: 'pRoute 质检标注', description: '标注当前 PCB 最可能布不通处: p/共形集/findings/verdict(pass|revise|abstain)',
    params: [{ name: 'opts', type: 'object', description: '{mode: model|rule|both} 缺省 model', required: false }],
    returns: { type: 'Promise<object>', description: 'proute-qc/1 标注 JSON, 含 contract 输出契约' } });
  edaObj.sys_ExternalApi.register('proute', 'recheck', async (prev, opts) => {
    const board = await collectBoard(edaObj);
    return qc.qcRecheck(prev || {}, board, predictFn(board, model), opts);
  }, { title: 'pRoute 质检复检', description: '改布局后复检: p 差分与 findings 增减',
    params: [{ name: 'prev', type: 'object', description: '上次 annotate 返回的标注', required: true }],
    returns: { type: 'Promise<object>', description: 'proute-qc/1 recheck 差分 JSON' } });
  return true;
}
try { // 扩展主线程加载即注册; Node 测试环境无 eda/qc 全局则跳过
  if (typeof eda !== 'undefined' && typeof qcAnnotate !== 'undefined')
    registerQcApi(eda, predict, MODEL, { qcAnnotate, qcRecheck });
} catch (e) { /* 注册失败不挡菜单预测 */ }
if (typeof module !== 'undefined') module.exports = { collectBoard, formatResult, runPredict, polygonPoints, registerQcApi,
  loadAiConfig, applyMovesInEda, runAiRevise, formatAiResult, makeAiProgressUi };
