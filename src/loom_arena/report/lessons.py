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
        return f"""<div class="lesson"><p>{self.intuition}</p>
        <div class="equation"><math display="block">{self.formula}</math></div>
        <table>{rows}</table><p class="example">{self.example}</p>
        {f"<strong>{note}</strong>" if note else ""}</div>"""


def frac(top: str, bottom: str) -> str:
    return f"<mfrac><mrow>{top}</mrow><mrow>{bottom}</mrow></mfrac>"


def sub(name: str, index: str) -> str:
    return f"<msub><mi>{name}</mi><mtext>{index}</mtext></msub>"


def integral(lo: str, hi: str, term: str) -> str:
    return f"<msubsup><mo>∫</mo><mn>{lo}</mn><mi>{hi}</mi></msubsup>{term}"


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
]


def cards(key: str, report: ArenaReport) -> str:
    return "".join(
        f"<details><summary>原理 · {lesson.title}</summary>{lesson.render(report)}</details>"
        for lesson in LESSONS
        if lesson.layer == key
    )
