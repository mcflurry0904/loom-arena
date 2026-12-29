"""公式课和单文件报告共用这份教材。排版只用浏览器自带的 MathML。"""

from dataclasses import dataclass
from html import escape

from ..models import ArenaReport


@dataclass(frozen=True)
class Lesson:
    layer: str
    title: str
    intuition: str
    formula: str
    symbols: str
    example: str
    metric: str = ""
    diagram: str = ""

    def render(self, report: ArenaReport | None = None) -> str:
        rows = "".join(
            f"<tr><th>{k}</th><td>{v}</td></tr>"
            for k, v in (item.split("=", 1) for item in self.symbols.split("|"))
        )
        note = ""
        if report and self.metric in report.drift:
            d = report.drift[self.metric]
            note = f"本卷中位数 {d.candidate:.4g}，参考卷 {d.baseline:.4g}。两组的 KS 距离为 {d.ks_d:.3g}。"
        elif report and self.metric:
            data = report.layers[self.layer].metrics
            values = data.get("keyboard" if self.metric == "fitts_corr" else "mode_collapse", data)
            value = values.get(self.metric)
            if value is not None:
                note = f"本卷实测 {value:.4g}（{escape(self.metric)}）。"
        return f"""<div class="lesson"><p>{self.intuition}</p>{self.diagram}
        <div class="equation"><math display="block">{self.formula}</math></div>
        <table>{rows}</table><p class="example">{self.example}</p>
        {f"<strong>{note}</strong>" if note else ""}</div>"""


def frac(top: str, bottom: str) -> str:
    return f"<mfrac><mrow>{top}</mrow><mrow>{bottom}</mrow></mfrac>"


def sub(name: str, index: str) -> str:
    return f"<msub><mi>{name}</mi><mtext>{index}</mtext></msub>"


def integral(lo: str, hi: str, term: str) -> str:
    return f"<msubsup><mo>∫</mo><mn>{lo}</mn><mi>{hi}</mi></msubsup>{term}"


def diagram(title: str, drawing: str) -> str:
    return (
        f'<svg role="img" aria-label="{escape(title)}" viewBox="0 0 500 152" '
        f'font-size="15" fill="#111827"><title>{escape(title)}</title>{drawing}</svg>'
    )


L1, L2, L3, ML = "l1_micro", "l2_session", "l3_matrix", "ensemble_ml"
LESSONS = [
    Lesson(
        L1,
        "滑动顺得反常吗？ · LDLJ",
        "加速度变得越突然，手势里的顿挫越明显。换算到同一尺度后，就能比较长短、快慢不同的滑动。",
        "<mi>LDLJ</mi><mo>=</mo><mo>−</mo><mi>ln</mi><mo>(</mo>"
        + frac(
            "<msup><mi>D</mi><mn>3</mn></msup>", "<msup>" + sub("v", "peak") + "<mn>2</mn></msup>"
        )
        + integral(
            "0",
            "D",
            "<msup><mrow><mo>‖</mo><mi>j</mi><mo>(</mo><mi>t</mi><mo>)</mo><mo>‖</mo></mrow><mn>2</mn></msup><mi>d</mi><mi>t</mi>",
        )
        + "<mo>+</mo><mi>ε</mi><mo>)</mo>",
        "D、t=整次滑动时长与其中某一时刻，单位为秒|vₚₑₐₖ=这次滑动最快时的速度|j(t)、‖ ‖²=位置的三阶导数，即加速度的变化率。横纵分量各平方再相加|∫、dt=沿时间把每一小段的顿挫累加|−ln、ε=取负自然对数，微小常数 10⁻⁹ 避免对零取对数",
        "想象端着水杯刹车。突然收脚容易把水晃出来。其他条件相同，顿挫能量越大，LDLJ 越小。考官还看多次滑动是否过分一致。",
        "ldlj",
    ),
    Lesson(
        L1,
        "手指有没有细微摆动？ · 6–15 Hz 功率谱",
        "先减去滑动的大弧线，再听一听侧向小摆动里，每秒 6 到 15 次的部分占多少。",
        "<mi>R</mi><mo>=</mo>"
        + frac(
            integral("6", "15", "<mi>P</mi><mo>(</mo><mi>f</mi><mo>)</mo><mi>d</mi><mi>f</mi>"),
            integral("1", "20", "<mi>P</mi><mo>(</mo><mi>f</mi><mo>)</mo><mi>d</mi><mi>f</mi>")
            + "<mo>+</mo><mi>ε</mi>",
        ),
        "R=指定频带占比|f、Hz=频率，每秒摆动几次|P(f)=用 Welch 方法估计的侧向偏移功率谱密度|∫、df=把所选频率范围的功率加起来，分子取 6–15，分母取 1–20|ε=10⁻⁹，防止分母为零",
        "如果总能量是 10 份，黄色频带里有 3 份，占比就约为 30%。采样率和滤波也会影响这个数，要对照相同设备。",
        "tremor_psd_ratio",
    ),
    Lesson(
        L1,
        "跨得越远，打字越慢吗？ · 费茨定律 Fitts’s Law",
        "按键距离越远、目标越窄，手指通常需要更多时间。考官看难度和耗时的排名是否一起上升。",
        sub("ID", "k")
        + "<mo>=</mo>"
        + sub("log", "2")
        + "<mo>(</mo><mn>1</mn><mo>+</mo>"
        + frac(sub("d", "k−1,k"), sub("W", "k"))
        + "<mo>)</mo><mspace width='1em'/><mi>ρ</mi><mo>=</mo><mi>Spearman</mi><mo>(</mo><mi>ID</mi><mo>,</mo><mi>T</mi><mo>)</mo>",
        "k、k−1=当前键和上一个键|d、W=两键中心距离和目标键宽，均为像素|ID、log₂=按键难度，用以 2 为底的对数压缩长距离|T=上一键抬起到下一键按下的时间，只取大于 0 且不超过 2000 毫秒的记录|ρ、Spearman=难度和耗时的排名相关系数，从 −1 到 1",
        "目标宽 40 像素，跨 40 像素难度是 1，跨 120 像素难度是 2。这里只看趋势，不要求用时也翻倍。",
        "fitts_corr",
    ),
    Lesson(
        L2,
        "刷屏像节拍器吗？ · Ljung–Box 自相关检验",
        "把决策间隔错开几拍，与原序列重叠。反复出现的长短节奏会在某些位置对上。",
        "<mi>Q</mi><mo>=</mo><mi>n</mi><mo>(</mo><mi>n</mi><mo>+</mo><mn>2</mn><mo>)</mo><munderover><mo>∑</mo><mrow><mi>k</mi><mo>=</mo><mn>1</mn></mrow><mi>h</mi></munderover>"
        + frac(
            "<msubsup><mi>r</mi><mi>k</mi><mn>2</mn></msubsup>", "<mi>n</mi><mo>−</mo><mi>k</mi>"
        ),
        "n=同一会话里相邻决策间隔的个数，至少 8 个|k、h=错开几拍和最多错开几拍，h 取 n 除以 5 的整数部分，限制在 5 到 10|rₖ=错开 k 拍的自相关系数，平方后正负相关都算|∑、Q=把各拍的证据累加，得到检验统计量|p=按 h 个自由度的卡方分布算右尾概率，越小越值得查",
        "1、3、1、3 秒看似有快有慢，错开两拍却完全重合。间隔恒定时无法算相关，程序单独标记并将 p 记作 0。报告汇总各会话中位数。",
        "ljung_box_p",
    ),
    Lesson(
        L3,
        "多台手机在排队吗？ · 环形平移置换检验",
        "把每台手机的一天想成钟面，分别拨动指针，保留各自节奏。看看随机错开后是否反而更常同时触屏。",
        sub("p", "互斥")
        + "<mo>=</mo>"
        + frac(
            "<mn>1</mn><mo>+</mo><munderover><mo>∑</mo><mrow><mi>k</mi><mo>=</mo><mn>1</mn></mrow><mi>N</mi></munderover><mi>𝟙</mi><mo>[</mo>"
            + sub("O", "k")
            + "<mo>≤</mo>"
            + sub("O", "实")
            + "<mo>+</mo><mi>ε</mi><mo>]</mo>",
            "<mn>1</mn><mo>+</mo><mi>N</mi>",
        ),
        "O实=实测至少两台手机同时触屏的毫秒数，同一时刻只算一次|Oₖ、k=第 k 次随机拨动后重叠了多久|N、∑=随机试验的总次数和逐次累加，默认 400 次|𝟙、ε=满足括号里的条件就记 1，否则记 0。10⁻⁹ 用于容忍舍入误差|p互斥=随机情况下重叠同样少或更少的估计概率，分子分母各加一",
        "8 台手机实测从不重叠，400 次错开后只有 1 次也如此，p 约为 2/401。还会把按下前 0.5 秒和抬起后 1.5 秒算入活跃时间再试一次。",
        "mutex_p_value",
    ),
    Lesson(
        "drift",
        "两组数字差多远？ · KS 与 Wasserstein",
        "把两卷的数字从小到大排好。KS 找累计比例差得最大的地方，Wasserstein 算把一组搬成另一组要搬多远。",
        sub("D", "KS")
        + "<mo>=</mo><msub><mo>max</mo><mi>x</mi></msub><mo>|</mo><mi>F</mi><mo>−</mo><mi>G</mi><mo>|</mo><mspace width='1em'/>"
        + sub("W", "标准")
        + "<mo>=</mo>"
        + frac(
            integral(
                "−∞", "∞", "<mo>|</mo><mi>F</mi><mo>−</mo><mi>G</mi><mo>|</mo><mi>d</mi><mi>x</mi>"
            ),
            "<mi>IQR</mi><mo>(</mo><mi>B</mi><mo>)</mo><mo>+</mo><mi>ε</mi>",
        ),
        "B、x=参考卷的样本集合和当前观察的数值|F、G=参考卷、机器卷各自小于等于 x 的比例|Dₖₛ、max=两条累计曲线最大的竖直差距|W标准、∫、dx=从最小到最大数值累加两曲线之间的面积，再除以参考卷的典型跨度|IQR、ε=第 75 与第 25 百分位之差，另加 10⁻⁹ 防止除零",
        "如果 80% 的参考动作在两秒内完成，机器只有 30%，KS 至少为 0.5。每组至少 6 个样本才比较。单项风险按 55% 的 KS 和 45% 的 tanh(0.65 × 标准化距离) 合成，再乘 100。",
    ),
    Lesson(
        ML,
        "模型怎么避免背答案？ · 5 折 OOF 集成",
        "参考卷轮流留出五分之一做小测，模型每次只学剩下的四份。用这些没见过的动作确定异常线，再用全部参考动作重训。",
        sub("S", "模型")
        + "<mo>=</mo><mn>0.35</mn>"
        + sub("S", "IF")
        + "<mo>+</mo><mn>0.35</mn>"
        + sub("S", "LOF")
        + "<mo>+</mo><mn>0.30</mn>"
        + sub("S", "M"),
        "S、IF=风险分与孤立森林，检查一个动作是否很容易被单独分开|LOF=局部离群因子，检查附近同类动作是否稀少|M=收缩协方差的平方马氏距离，检查多个特征的搭配|OOF=每条参考动作由没学过它的那一折打分。各模型用折外第 95 百分位划线",
        "至少要有 20 次参考滑动和 6 次待测滑动。若三个模型分别给 40、20、60 分，加权是 39 分。各模型把越线比例占 75%、平均超出幅度经压缩后占 25%。",
    ),
    Lesson(
        ML,
        "每次都太像上一次？ · 方差坍缩",
        "即使每个动作单看都很普通，整批滑动过于雷同也会引起注意。这里主要比较中间一半数据的跨度。",
        sub("r", "j")
        + "<mo>=</mo>"
        + frac(sub("A", "测,j"), sub("A", "参,j"))
        + "<mspace width='1em'/>"
        + sub("S", "下限")
        + "<mo>=</mo><mn>100</mn><mo>(</mo><mn>1</mn><mo>−</mo><mi>median</mi><mo>(</mo><mi>r</mi><mo>)</mo><mo>)</mo>",
        "j、测、参=第 j 项滑动特征，分别取机器卷和参考卷|A=第 75 与第 25 百分位之差。参考跨度为零时两卷都改用标准差，仍为常量的参考项跳过|rⱼ、median=两卷跨度的比值，以及全部有效比值的中位数|S下限=仅当严格超过一半的有效比值小于 0.45 时生效，模型只补差额",
        "8 项里 5 项变得很窄，全部比值中位数为 0.3，则模型至少给 70 分。原来已给 80 分就不再加。恰好 4 项时不会触发。",
        "median_ratio",
    ),
    Lesson(
        "total",
        "最后怎么合成暴露风险分？",
        "先剔除没法判断或权重为零的项目，再把剩余权重按比例分到 100%。全部缺失时不出分。",
        "<mi>S</mi><mo>=</mo>"
        + frac(
            "<msub><mo>∑</mo><mi>i</mi></msub>" + sub("w", "i") + sub("S", "i"),
            "<msub><mo>∑</mo><mi>i</mi></msub>" + sub("w", "i"),
        ),
        "S、Sᵢ=总分和每项风险分，分数越高偏差越明显|i、wᵢ=参与计分的项目和配置权重，默认手部 35%、节奏 25%、多机 25%、模型 15%|∑=只对参与计分的项目求和",
        "只有手部得 60 分、节奏得 30 分时，总分为 (35 × 60 + 25 × 30) ÷ 60 = 47.5。缺项没有被当成零分。",
    ),
    Lesson(
        "physical",
        "压头偏了，还是规划改了？ · 单应性逆投影",
        "四组标定点把屏幕像素和机架毫米坐标对应起来。把 L2 规划用逆矩阵投回屏幕，就能分别看规划偏移和执行误差。",
        sub("p", "2")
        + "<mo>∼</mo><msup><mi>H</mi><mn>−1</mn></msup>"
        + sub("q", "2")
        + "<mspace width='1em'/>"
        + sub("e", "执行")
        + "<mo>=</mo><mo>‖</mo>"
        + sub("p", "4")
        + "<mo>−</mo>"
        + sub("p", "2")
        + "<mo>‖</mo>",
        "H、∼=像素到毫米的单应矩阵。齐次坐标除以最后一个分量后得到平面坐标|q₂、p₂=生产规划的毫米位置及其逆投影像素位置|p₄=屏幕触控实测位置。L3 网关回执用于核对状态和时序",
        "L1 想点横坐标 100，L2 规划到 108，L4 实测 110。纵坐标相同时，执行门禁看 2 px，规划偏移 8 px 单独展示。",
        diagram=diagram(
            "横轴上的意图、规划和实际落点",
            """
          <path d="M45 73H455" stroke="#CBD5E1" stroke-width="2"/>
          <path d="M55 73H81M68 60V86" stroke="#64748B" stroke-width="3"/>
          <circle cx="348" cy="73" r="12" stroke="#2563EB" stroke-width="3" fill="none"/>
          <circle cx="418" cy="73" r="7" fill="#B91C1C"/>
          <path d="M68 99V106H348V99" stroke="#2563EB" fill="none"/>
          <path d="M348 99V106H418V99" stroke="#B91C1C" fill="none"/>
          <g text-anchor="middle"><text x="68" y="40">L1 意图</text>
          <text x="325" y="40" fill="#17479F">L2 规划</text><text x="434" y="40">L4 实测</text>
          <text x="208" y="134" fill="#17479F">规划偏移 8 px</text>
          <text x="383" y="134" fill="#B91C1C">执行误差 2 px</text></g>""",
        ),
    ),
    Lesson(
        "physical",
        "换个方向，落点还一样吗？ · 双向回程背隙",
        "同一槽位的同一锚点分别从两侧趋近。每次先扣掉规划位置，再对两个方向做差，减少固定标定偏置的影响。",
        sub("B", "x")
        + "<mo>=</mo><mo>|</mo>"
        + frac(
            "<msub><mo>∑</mo><mi>i</mi></msub><mo>(</mo>"
            + sub("μ", "i,+")
            + "<mo>−</mo>"
            + sub("μ", "i,−")
            + "<mo>)</mo>",
            "<mi>n</mi>",
        )
        + "<mo>|</mo>",
        "μᵢ,₊、μᵢ,₋=第 i 个锚点沿正向、负向趋近的平均有符号执行偏差，单位为毫米|n=两个方向都测到的锚点数。缺方向的锚点不参与该轴计算|Bₓ=配对差的均值取绝对值。Y 轴同理，方向性偏置另列",
        "同一锚点正向平均偏差为 +0.4 mm，反向为 −0.2 mm。两者相差 0.6 mm。若都多出 0.1 mm，差值仍是 0.6 mm。",
        diagram=diagram(
            "同一锚点正反向趋近的落点差",
            """
          <path d="M233 12V135" stroke="#64748B" stroke-dasharray="5 4"/>
          <path d="M50 48H313L301 40M313 48L301 56" stroke="#2563EB" stroke-width="3" fill="none"/>
          <path d="M450 104H193L205 96M193 104L205 112" stroke="#0F766E" stroke-width="3" fill="none"/>
          <text x="50" y="33" fill="#17479F">正向趋近</text><text x="325" y="53">+0.4 mm</text>
          <text x="450" y="130" text-anchor="end" fill="#0F766E">反向趋近</text>
          <text x="181" y="109" text-anchor="end">−0.2 mm</text>
          <path d="M193 73V81H313V73" stroke="#B91C1C" fill="none"/>
          <text x="254" y="70" text-anchor="middle" fill="#B91C1C">0.6 mm</text>
          <text x="233" y="147" text-anchor="middle">锚点</text>""",
        ),
    ),
    Lesson(
        "physical",
        "同一条直线为什么也会偏？ · 细采样离散 Fréchet",
        "按先后次序配对两条折线上的点，每一步可推进其中一条或同时推进。比较所有走法，取最大距离最小的那一种。",
        sub("d", "F")
        + "<mo>=</mo><msub><mo>min</mo><mi>π</mi></msub>"
        + "<msub><mo>max</mo><mrow><mo>(</mo><mi>i</mi><mo>,</mo><mi>j</mi>"
        + "<mo>)</mo><mo>∈</mo><mi>π</mi></mrow></msub><mo>‖</mo>"
        + sub("p", "i")
        + "<mo>−</mo>"
        + sub("q", "j")
        + "<mo>‖</mo>",
        "π=从首点到尾点、保序且不跳点的一组配对|pᵢ、qⱼ=先在毫米空间将 L2 与 L4 分段补点，步长不超过 0.5 mm，再按所需单位比较|dᶠ=最佳配对中的最大距离。补点只用于几何，不增加原始采样率",
        "L2 只有 0 和 4 mm 两点，L4 每 0.5 mm 一点。直接配对时中间点离任一端都差 2 mm。把 L2 也细分后，这两条重合轨迹的距离为零。",
        diagram=diagram(
            "长度四毫米的同一直线细分前后",
            """
          <path d="M114 32H450M114 76H450M114 120H450" stroke="#CBD5E1" stroke-width="2"/>
          <text x="8" y="37">原始 L2</text><text x="8" y="81">实测 L4</text>
          <text x="8" y="125">细分 L2</text>
          <path d="M114 32L282 76L450 32" fill="none" stroke="#B91C1C" stroke-dasharray="4 4"/>
          <circle cx="114" cy="32" r="5" fill="#2563EB"/><circle cx="450" cy="32" r="5" fill="#2563EB"/>
          <g text-anchor="middle"><text x="114" y="17">0</text><text x="282" y="17">2 mm</text>
          <text x="450" y="17">4 mm</text></g>"""
            + "".join(
                f'<circle cx="{114 + 42 * i}" cy="{y}" r="5" fill="{color}"/>'
                for i in range(9)
                for y, color in [(76, "#0F766E"), (120, "#2563EB")]
            ),
        ),
    ),
    Lesson(
        "physical",
        "按压短到什么程度会漏？ · 电磁铁回归与死区",
        "用实际规划的脉宽做横轴，用屏幕从按下到抬起的时长做纵轴。只对完整触控拟合直线，漏点单独用于估计触发下界。",
        sub("t", "L4")
        + "<mo>=</mo><mi>a</mi>"
        + sub("t", "L2")
        + "<mo>+</mo><mi>b</mi><mo>+</mo><mi>ε</mi>",
        "a=回归斜率，理想值为 1，明显偏离时先复核时钟|b、ε=净时长偏置和单次残差，单位为毫秒。截距不能单独区分吸合与释放延迟|触发下界=比本次所有失败脉宽都长的最短成功 L2 脉宽，未扫描的范围仍然未知",
        "本次 30、45 ms 失败，从 60 ms 起均成功，观测下界为 60 ms。若截距为 +10 ms，先核实释放延迟，再判断吸合等待是否需要调低。",
        diagram=diagram(
            "低脉宽漏点、理想线和正截距拟合示意",
            """
          <path d="M58 12V119H457" fill="none" stroke="#64748B"/>
          <path d="M58 119L430 28" stroke="#94A3B8" stroke-dasharray="6 4"/>
          <path d="M58 110L430 19" stroke="#2563EB" stroke-width="2"/>
          <path d="M132 103l10 10m-10 0l10 -10M172 103l10 10m-10 0l10 -10" stroke="#B91C1C" stroke-width="2"/>
          <path d="M217 28V119" stroke="#0F766E" stroke-dasharray="3 4"/>
          <g fill="#0F766E"><circle cx="217" cy="71" r="5"/><circle cx="283" cy="55" r="5"/>
          <circle cx="404" cy="25" r="5"/><text x="217" y="141" text-anchor="middle">60 ms</text></g>
          <text x="70" y="25">L4 接触时长</text><text x="135" y="92" fill="#B91C1C">漏点</text>
          <text x="452" y="141" text-anchor="end">L2 规划脉宽</text>
          <text x="303" y="89" fill="#17479F">拟合线高于理想线</text>""",
        ),
    ),
    Lesson(
        "audit",
        "考官会漏判或误报吗？ · 自检混淆矩阵",
        "先给样本标明已知故障和正常对照，独立运行物理门禁与行为分层检查。再将判断与预期逐项对照。",
        "<mtext>捕获率</mtext><mo>=</mo>"
        + frac("<mi>TP</mi>", "<mi>TP</mi><mo>+</mo><mi>FN</mi>")
        + "<mspace width='1em'/><mtext>误报率</mtext><mo>=</mo>"
        + frac("<mi>FP</mi>", "<mi>FP</mi><mo>+</mo><mi>TN</mi>"),
        "TP、FN=已知故障中被抓到和未被抓到的数量|FP、TN=正常对照中被误判和正确通过的数量|判断依据=故障须触发 FAIL 或 HIGH_RISK，正常对照须获 PASS。警告不能当作通过",
        "示例中八类故障全部触发告警，两项正常对照均通过。这个结果只描述这十例。若留出样本来自合成参考，仍须补录真人标准卷再检验。",
        diagram=diagram(
            "教学示例，八项捕获，两项正确通过",
            """
          <rect x="164" y="38" width="145" height="48" fill="#DCFCE7"/>
          <rect x="313" y="38" width="145" height="48" fill="#FEF2F2"/>
          <rect x="164" y="90" width="145" height="48" fill="#FEF2F2"/>
          <rect x="313" y="90" width="145" height="48" fill="#DCFCE7"/>
          <g text-anchor="middle"><text x="236" y="24">判为异常</text><text x="386" y="24">通过</text>
          <text x="90" y="68">已知故障</text><text x="90" y="120">正常对照</text>
          <g font-weight="700" font-size="18"><text x="236" y="68">TP　8</text>
          <text x="386" y="68">FN　0</text><text x="236" y="120">FP　0</text>
          <text x="386" y="120">TN　2</text></g></g>""",
        ),
    ),
]


def cards(key: str, report: ArenaReport) -> str:
    return "".join(
        f"<details><summary>原理 · {lesson.title}</summary>{lesson.render(report)}</details>"
        for lesson in LESSONS
        if lesson.layer == key
    )
