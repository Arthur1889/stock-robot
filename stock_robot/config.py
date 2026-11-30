"""全局配置、环境变量、指数清单与筛选规则。"""

import os
import re
from datetime import timedelta, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
QDII_CACHE_FILE = os.path.join(DATA_DIR, "qdii_cache.json")

BEIJING_TZ = timezone(timedelta(hours=8))

# 从环境变量读取 Telegram 凭据
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Referer": "https://fundf10.eastmoney.com/",
}

# ==================== 报表 1：A股/港股核心指数清单 ====================
# (展示名称, 新浪实时代码, 蛋卷估值代码)
CN_BROAD_SPECS = [
    ("沪深300 (白马蓝筹)", "sh000300", "SH000300"),
    ("创业板指 (科技成长)", "sz399006", "SZ399006"),
    ("中证500 (中小盘)", "sh000905", "SH000905"),
    ("中证1000 (微盘代表)", "sh000852", "SH000852"),
]

CN_INDUSTRY_SPECS = [
    ("中证白酒 (消费核心)", "sz399997", "SZ399997"),
    ("全指信息 (芯片硬科技)", "sh000993", "SH000993"),
    ("科创50 (半导体科创)", "sh000688", "SH000688"),
    ("恒生科技 (港股互联)", "rt_hkHSTECH", "HKHSTECH"),
]

# ==================== 报表 2：纳指 100 QDII 基金公司简称映射 ====================
FIRM_MAP = {
    "大成": "大成", "华夏": "华夏", "博时": "博时", "南方": "南方",
    "嘉实": "嘉实", "天弘": "天弘", "汇添富": "汇添富", "摩根": "摩根",
    "万家": "万家", "华泰柏瑞": "华泰", "招商": "招商", "宝盈": "宝盈",
    "华安": "华安", "国泰": "国泰", "易方达": "易方达", "广发": "广发",
    "建信": "建信", "富国": "富国", "景顺": "景顺",
}

# ==================== 报表 3：全球主要股指清单 ====================
# (显示简称, 行情源, 代码, 蛋卷估值代码, Yahoo参考ETF代码)
GLOBAL_INDICES_SPEC = [
    ("纳指100", "yahoo", "^NDX", "NDX", "QQQ"),
    ("标普500", "yahoo", "^GSPC", "SP500", "SPY"),
    ("道琼斯", "yahoo", "^DJI", None, "DIA"),
    ("德国DAX", "yahoo", "^GDAXI", "GDAXI", "EWG"),
    ("英国富时", "yahoo", "^FTSE", None, "EWU"),
    ("法国CAC", "yahoo", "^FCHI", None, "EWQ"),
    ("欧洲50", "yahoo", "^STOXX50E", None, "FEZ"),
    ("日经225", "yahoo", "^N225", None, "EWJ"),
    ("印度孟买", "yahoo", "^BSESN", "935600", "INDA"),
    ("韩国综合", "yahoo", "^KS11", None, "EWY"),
    ("恒生指数", "yahoo", "^HSI", "HKHSI", None),
    ("沪深300", "zh_sina", "sh000300", "SH000300", None),
]

# ==================== 报表 4：政经政策筛选规则 ====================
WSCN_API_HOSTS = ["api-one-wscn.awtmt.com", "api-one.wallstcn.com"]

NEWS_NOISE_RE = re.compile(
    r"见闻历|神历|会员|课程|优惠|点击|风险提示|快评|专题片|今晚播出|致信祝贺|复信|贺电|友谊|文艺|联欢|天气预报|"
    r"文化情缘|的来信|结束出访|回到北京|抵达.*出席|宣讲团|防长|国防部长|召回|爱泼斯坦|甲醛|烹饪协会|"
    r"13F|段永平|捐股|AI央行|知乎|声网|短剧|整点回顾|盘中涨超|临停"
)

INTL_MARKET_POLICY_RE = re.compile(
    r"美联储|鲍威尔|哈马克|威廉姆斯|沃勒|古尔斯比|卡什卡利|FOMC|利率决议|点阵图|缩表|加息|降息|"
    r"欧央行|拉加德|日本央行|日央行|植田和男|英国央行|贝利|瑞士央行|强美元|弱美元|美元流动性|美债收益率|美债|"
    r"关税|出口管制|芯片限制|贸易战|贸易协议|制裁|财政刺激|债务上限|白宫|特朗普.*(?:关税|贸易|美联储|加息|降息)|"
    r"通胀|PCE|非农|(?:美国|日本|欧元区|欧洲)(?:CPI|PPI|GDP|失业率|经济)"
)

DOMESTIC_MARKET_POLICY_RE = re.compile(
    r"人民银行|中国央行|央行.*(?:降|利率|货币|流动性|再贷款)|降准|LPR|MLF|逆回购|再贷款|互换便利|人民币.*(?:中间价|汇率)|"
    r"证监会|金监总局|中长期资金|长线资金|资本市场|稳市场|并购重组|市值管理|退市|分红新规|IPO节奏|"
    r"财政部|国家发改委|发改委|工信部|商务部|国常会|政治局.*经济|中央经济工作会议|特别国债|化债|赤字|稳增长|促消费|以旧换新|房地产.*(?:政策|金融)|专项债|"
    r"中加经济财金|本币使用|出口管制.*(?:中方|商务部|外交部)"
)

MARKET_FLOW_RE = re.compile(
    r"宽基ETF|ETF|成交额|放量|沪深300|创业板指|科创50|恒指|恒科指|纳指|标普|芯片|半导体|台积电|英伟达|AI|国债|原油|黄金|瑞银|高盛|大摩|摩根大通|德银|中金|中国股票"
)
