"""把上传 DSN 本地预测注入 docs/index.html (幂等, 标记段替换)."""
import pathlib, re
root = pathlib.Path(__file__).resolve().parent.parent
html_p = root / "docs/index.html"
s = html_p.read_text()
section = '''<!--UPLOAD-START-->
<h2>上传你的板子试试</h2>
<p class="sub">选一个 Specctra DSN 文件, 在你浏览器里本地算, 不上传服务器。嘉立创 EDA 导出 DSN, KiCad 导出 Specctra DSN 都行。</p>
<style>#up-drop{border:2px dashed #48484f;border-radius:18px;padding:34px 20px;text-align:center;cursor:pointer;color:#c7c7cc;margin:18px 0}
#up-drop.over{border-color:#ff9f0a;color:#fff}#up-result{display:none;grid-template-columns:.75fr 1.7fr}
@media(max-width:760px){#up-result{grid-template-columns:1fr}}#up-heat,#up-board{width:100%;aspect-ratio:1;border-radius:14px;background:#000;display:block}
.up-figs{display:grid;grid-template-columns:1fr 1fr;gap:14px}.up-figs figure{margin:0}.up-figs figcaption{color:#c7c7cc;font-size:14px;margin-top:8px;line-height:1.6}
@media(max-width:760px){.up-figs{grid-template-columns:1fr}}
#up-err{color:#ff453a;min-height:24px}</style>
<div id="up-drop">把 .dsn 文件拖到这里, 或点这里选文件<input type="file" id="up-file" accept=".dsn" hidden></div>
<p class="note">手边没板子? 先拿示例练手: 三块合成演示板, 不是真实产品, 器件都用 SOIC-8 占位, 密度故意拉开。下载后拖回来, 或直接点「跑一遍」。</p>
<style>.exgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:12px;margin:16px 0}
.excard{background:#17171d;border:1px solid #2c2c34;border-radius:18px;padding:18px}
.excard b{font-size:19px}.excard .exp{font-size:34px;font-weight:800;margin:8px 0 2px}
.excard p{color:#c7c7cc;line-height:1.65;margin:8px 0}.excard button{padding:10px 14px;font-size:15px;margin:6px 6px 0 0}</style>
<div class="exgrid">
<div class="excard"><b>温湿度传感器板</b><div class="exp" style="color:#30d158">p 0.795 · 大概率布通</div>
<p>10 个器件摊在 70×45mm 上: 主控、温湿度/气压传感器、存储、显示驱动。连线多是邻近短线 (I2C、SPI、串口), 不挤。</p>
<a href="example-green.dsn" download="proute-example-green-sensor.dsn"><button type="button">下载 DSN</button></a>
<button type="button" class="up-example" data-file="example-green.dsn" data-name="温湿度传感器板.dsn">跑一遍</button></div>
<div class="excard"><b>电机驱动控制板</b><div class="exp" style="color:#ff9f0a">p 0.575 · 弃权</div>
<p>15 个器件挤在 65×45mm: 三相 PWM、霍尔、电流采样加通信口, 交叉线明显变多。p 落在拿不准区间, pRoute 不硬判, 建议先跑快速档实测。</p>
<a href="example-abstain.dsn" download="proute-example-abstain-motor.dsn"><button type="button">下载 DSN</button></a>
<button type="button" class="up-example" data-file="example-abstain.dsn" data-name="电机驱动控制板.dsn">跑一遍</button></div>
<div class="excard"><b>随机交叉压力板</b><div class="exp" style="color:#ff453a">p 0.067 · 大概率布不通</div>
<p>24 个器件塞进 60×40mm, 42 个网络全板乱连, 这是故意做难的压力测试, 不是正常设计。热图整片发亮, 快速档大概率失败。</p>
<a href="example-red.dsn" download="proute-example-red-pressure.dsn"><button type="button">下载 DSN</button></a>
<button type="button" class="up-example" data-file="example-red.dsn" data-name="随机交叉压力板.dsn">跑一遍</button></div>
</div>
<p id="up-err"></p>
<section class="panel" id="up-result"><div>
<div class="note" id="up-name"></div>
<div class="p" id="up-p"></div><div class="verdict" id="up-verdict"></div>
<p class="note" id="up-meta"></p><p class="note" id="up-advice"></p>
<div class="axis"><div class="dot" id="up-dot"></div></div>
<div class="labels"><span>0 倾向布不通</span><span>拿不准</span><span>1 倾向布通</span></div>
</div><div class="up-figs">
<figure><canvas id="up-board" width="512" height="512"></canvas>
<figcaption>板子布局: 白框器件 (带位号), 黄点焊盘, 彩线同网络飞线, 绿框板框。</figcaption></figure>
<figure><canvas id="up-heat" width="512" height="512"></canvas>
<figcaption>拥塞热图, 越亮越挤。p 是给定努力档下自动布线完成的估计, 不是无条件保证。</figcaption></figure>
</div></section>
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
import subprocess, sys
subprocess.run([sys.executable, str(root / "demo-site/make_examples.py")], check=True)
print(len(s))
