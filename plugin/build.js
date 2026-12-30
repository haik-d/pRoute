// 打包: node build.js -> build/dist/proute-predict_v<version>.eext (zip)
// dist/index.js = model.js + predict.js + index.js 拼接 (扩展主线程单脚本, 无模块系统时亦可跑).
// .eext 结构按官方 SDK 文档 (extension.json + dist/ + iframe/ + images/);
// 未在真实 EDA 导入验证前, 导入失败请走官方 SDK: npx github:easyeda/easyeda-api-sdk
'use strict';
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process');
const root = __dirname;
fs.mkdirSync(path.join(root, 'dist'), { recursive: true });
fs.mkdirSync(path.join(root, 'build/dist'), { recursive: true });
fs.mkdirSync(path.join(root, 'images'), { recursive: true });
// 模型从 delivery 同步, 防漂移
const model = JSON.parse(fs.readFileSync(path.join(root, '../delivery/data/gbm_struct_model.json'), 'utf8'));
fs.writeFileSync(path.join(root, 'src/model.js'),
  '// 由 delivery/data/gbm_struct_model.json 生成, 勿手改. 千板版 train462, test231 AUC 0.851\nconst MODEL=' +
  JSON.stringify(model) + ';\nif(typeof module!=="undefined")module.exports=MODEL;\n');
const oodRef = JSON.parse(fs.readFileSync(path.join(root, '../delivery/data/ood_reference.json'), 'utf8'));
fs.writeFileSync(path.join(root, 'src/ood.js'),
  '// 由 delivery/data/ood_reference.json 生成, 勿手改\nconst OOD_REF=' +
  JSON.stringify(oodRef) + ';\nif(typeof module!=="undefined")module.exports=OOD_REF;\n');
const bundle = ['src/model.js', 'src/ood.js', 'src/predict.js', 'src/qc.js', 'src/ai.js', 'src/index.js']
  .map(f => fs.readFileSync(path.join(root, f), 'utf8')).join('\n');
fs.writeFileSync(path.join(root, 'dist/index.js'), bundle);
if (!fs.existsSync(path.join(root, 'images/logo.png'))) {
  // 1x1 PNG 占位, 发布前换正式 logo
  fs.writeFileSync(path.join(root, 'images/logo.png'),
    Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8Xw8AAwMCAO+ip1sAAAAASUVORK5CYII=', 'base64'));
}
const ext = JSON.parse(fs.readFileSync(path.join(root, 'extension.json'), 'utf8'));
// 嘉立创 EDA 要求 uuid 为 32 位十六进制字符串 (无连字符), 带连字符的标准 UUID 导入报"不符合规范"
if (!/^[0-9a-f]{32}$/.test(ext.uuid || '')) {
  throw new Error('extension.json uuid 须为 32 位小写十六进制 (无连字符), 当前: ' + ext.uuid);
}
const ver = ext.version;
const out = path.join(root, `build/dist/proute-predict_v${ver}.eext`);
try { fs.unlinkSync(out); } catch (e) {}
execFileSync('zip', ['-r', out, 'extension.json', 'dist', 'iframe', 'images'], { cwd: root, stdio: 'inherit' });
console.log('built', out, fs.statSync(out).size, 'bytes');
