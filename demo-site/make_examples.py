"""生成演示站三块合成示例 DSN: 绿(能布通)/橙(弃权)/红(布不通).

都是合成演示板, 不是真实产品工程: 器件统一用 SOIC-8 封装占位,
网络按功能命名但连接做了简化。密度故意拉开, 让用户一眼看懂
三种判定长什么样。种子固定, p 值可复现:
  example-green.dsn  温湿度传感器板 10 器件 70x45mm p~0.795 {1}
  example-abstain.dsn 电机驱动控制板 15 器件 65x45mm p~0.575 {0,1}
  example-red.dsn    随机交叉压力板 24 器件 60x40mm p=0.067 {0}
红板沿用 delivery/examples/sample.dsn (同一文件, 换个说得清的名字)。
"""
import pathlib, random, shutil

root = pathlib.Path(__file__).resolve().parent.parent
PADS = [(-1900, -1270 + i * 635) for i in range(4)] + \
       [(1900, -1270 + i * 635) for i in range(4)]


def gen(name, W, H, cols, rows, net_names, seed, local):
    rng = random.Random(seed)
    comps = []
    for i in range(cols * rows):
        x = W * (i % cols + 0.5) / cols + rng.uniform(-1200, 1200)
        y = H * (i // cols + 0.5) / rows + rng.uniform(-1200, 1200)
        comps.append((f"U{i+1}", x, y, rng.choice([0, 90, 180, 270])))
    nets = {}
    for net in net_names:
        a = rng.randrange(len(comps))
        if rng.random() < local:
            cand = [j for j in range(len(comps))
                    if abs(j % cols - a % cols) + abs(j // cols - a // cols) <= 2 and j != a]
            members = [a] + rng.sample(cand, min(len(cand), rng.randint(1, 2)))
        else:
            members = rng.sample(range(len(comps)), rng.randint(2, 4))
        nets[net] = [(comps[m][0], str(rng.randint(1, 8))) for m in members]
    nets["GND"] = [(c[0], "1") for c in comps[::2]]
    nets["VCC"] = [(c[0], "8") for c in comps[1::2]]
    L = [f"(pcb {name}", " (parser)", " (resolution um 10)", " (unit um)",
         " (structure", "  (layer F.Cu (type signal))",
         "  (layer B.Cu (type signal))",
         f"  (boundary (path pcb 0 0 0 {W} 0 {W} {H} 0 {H} 0 0))", " )",
         " (library", "  (image SOIC8"]
    for j, (px, py) in enumerate(PADS):
        L.append(f"   (pin Pad {j+1} {px} {py})")
    L += ["   (outline (path signal 0 -2500 -2000 2500 -2000 2500 2000 -2500 2000 -2500 -2000))",
          "  )", " )", " (placement", "  (component SOIC8"]
    for r, x, y, a in comps:
        L.append(f"   (place {r} {x:.0f} {y:.0f} front {a})")
    L += ["  )", " )", " (network"]
    for net, m in nets.items():
        L.append(f"  (net {net} (pins " + " ".join(f"{r}-{p}" for r, p in m) + "))")
    L += [" )", ")"]
    return "\n".join(L) + "\n"


EXAMPLES = {
    # 温湿度传感器板: 主控+传感器+存储+显示, 器件摊得开, 连线多是邻近短线
    "example-green.dsn": gen(
        "sensor-board", 70000, 45000, 5, 2,
        ["I2C_SDA", "I2C_SCL", "SPI_MOSI", "SPI_MISO", "SPI_SCK", "SPI_CS",
         "UART_TX", "UART_RX", "LED_DRIVE", "KEY_IN", "ADC_IN", "IRQ",
         "RST", "BOOT"], seed=0, local=0.95),
    # 电机驱动控制板: 器件和交叉线都多一档, p 落在拿不准区间
    "example-abstain.dsn": gen(
        "motor-control", 65000, 45000, 5, 3,
        ["PWM_A", "PWM_B", "PWM_C", "HALL_A", "HALL_B", "HALL_C",
         "I2C_SDA", "I2C_SCL", "SPI_MOSI", "SPI_MISO", "SPI_SCK", "SPI_CS",
         "UART_TX", "UART_RX", "ADC_CUR", "ADC_BAT", "EN_DRV", "FAULT",
         "LED_DRIVE", "KEY_IN", "IRQ", "RST"], seed=3, local=0.7),
}

if __name__ == "__main__":
    for fn, text in EXAMPLES.items():
        (root / "docs" / fn).write_text(text)
    shutil.copyfile(root / "delivery/examples/sample.dsn",
                    root / "docs/example-red.dsn")
    print(" ".join(EXAMPLES), "example-red.dsn")
