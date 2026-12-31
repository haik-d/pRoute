"""把上传 DSN 本地预测注入 docs/index.html (幂等, 标记段替换)."""
import pathlib, re
root = pathlib.Path(__file__).resolve().parent.parent
html_p = root / "docs/index.html"
s = html_p.read_text()
section = '''<!--UPLOAD-START-->
<h2>上传你的板子试试</h2>
<p class="sub">选一个 Specctra DSN 文件, 在你浏览器里本地算, 不上传服务器。嘉立创 EDA 导出 DSN, KiCad 导出 Specctra DSN 都行。</p>
<style>#up-drop{border:2px dashed #48484f;border-radius:18px;padding:34px 20px;text-align:center;cursor:pointer;color:#c7c7cc;margin:18px 0}
#up-drop.over{border-color:#ff9f0a;color:#fff}#up-result{display:none}#up-heat{width:100%;aspect-ratio:1;border-radius:14px;background:#000}
#up-err{color:#ff453a;min-height:24px}</style>
<div id="up-drop">把 .dsn 文件拖到这里, 或点这里选文件<input type="file" id="up-file" accept=".dsn" hidden></div>
<p class="note">手边没板子? 先下载示例, 再拖回来试; 也可以直接点按钮用示例跑一遍。示例是合成板, p 约 0.067, 判定布不通。</p>
<p><a href="sample.dsn" download="proute-sample.dsn"><button type="button">下载示例 DSN</button></a>
<button type="button" id="up-sample">用示例直接试</button></p>
<p id="up-err"></p>
<section class="panel" id="up-result"><div>
<div class="note" id="up-name"></div>
<div class="p" id="up-p"></div><div class="verdict" id="up-verdict"></div>
<p class="note" id="up-meta"></p><p class="note" id="up-advice"></p>
<div class="axis"><div class="dot" id="up-dot"></div></div>
<div class="labels"><span>0 布不通</span><span>拿不准</span><span>1 布通</span></div>
</div><div><canvas id="up-heat" width="512" height="512"></canvas>
<p class="note">拥塞热图, 越亮越挤。p 是给定努力档下自动布线完成的估计, 不是无条件保证。</p></div></section>
<!--UPLOAD-END-->
'''
js = "\n".join((root / f).read_text() for f in
               ["plugin/src/model.js", "plugin/src/ood.js",
                "plugin/src/predict.js", "demo-site/dsn_upload.js"])
script = "<!--UPLOAD-JS-START--><script>\n" + js + "\n</script><!--UPLOAD-JS-END-->"
s = re.sub(r'<!--UPLOAD-START-->.*?<!--UPLOAD-END-->\n', '', s, flags=re.S)
s = re.sub(r'<!--UPLOAD-JS-START-->.*?<!--UPLOAD-JS-END-->', '', s, flags=re.S)
assert '<h2>AI 改完，再验一遍</h2>' in s and '</body></html>' in s
s = s.replace('<h2>AI 改完，再验一遍</h2>', section + '<h2>AI 改完，再验一遍</h2>', 1)
s = s.replace('</body></html>', script + '</body></html>', 1)
html_p.write_text(s)
(root / "docs/sample.dsn").write_bytes((root / "delivery/examples/sample.dsn").read_bytes())
print(len(s))
