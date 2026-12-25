# -*- coding: utf-8 -*-
"""獨立專案 msbk-tri-strategy 全市場掃描池：台股動態全市場備援池（301 檔）＋ 美股全主流池（S&P 500 + Nasdaq 100 + SOX + AI）。"""

TW_UNIVERSE = [
  [
    "0050",
    "元大台灣50",
    "TW"
  ],
  [
    "00757",
    "統一FANG+",
    "TW"
  ],
  [
    "1215",
    "卜蜂",
    "TW"
  ],
  [
    "1216",
    "統一",
    "TW"
  ],
  [
    "1229",
    "聯華",
    "TW"
  ],
  [
    "1301",
    "台塑",
    "TW"
  ],
  [
    "1303",
    "南亞",
    "TW"
  ],
  [
    "1319",
    "東陽",
    "TW"
  ],
  [
    "1325",
    "恆大",
    "TW"
  ],
  [
    "1402",
    "遠東新",
    "TW"
  ],
  [
    "1476",
    "儒鴻",
    "TW"
  ],
  [
    "1477",
    "聚陽",
    "TW"
  ],
  [
    "1503",
    "士電",
    "TW"
  ],
  [
    "1513",
    "中興電",
    "TW"
  ],
  [
    "1519",
    "華城",
    "TW"
  ],
  [
    "1536",
    "和大",
    "TW"
  ],
  [
    "1591",
    "駿吉-KY",
    "TWO"
  ],
  [
    "1597",
    "直得",
    "TW"
  ],
  [
    "1709",
    "和益",
    "TW"
  ],
  [
    "1717",
    "長興",
    "TW"
  ],
  [
    "1795",
    "美時",
    "TW"
  ],
  [
    "2002",
    "中鋼",
    "TW"
  ],
  [
    "2006",
    "東和鋼鐵",
    "TW"
  ],
  [
    "2049",
    "上銀",
    "TW"
  ],
  [
    "2059",
    "川湖",
    "TW"
  ],
  [
    "2061",
    "風青",
    "TWO"
  ],
  [
    "2211",
    "長榮鋼",
    "TW"
  ],
  [
    "2233",
    "宇隆",
    "TW"
  ],
  [
    "2254",
    "巨鎧精密-創",
    "TW"
  ],
  [
    "2301",
    "光寶科",
    "TW"
  ],
  [
    "2303",
    "聯電",
    "TW"
  ],
  [
    "2308",
    "台達電",
    "TW"
  ],
  [
    "2313",
    "華通",
    "TW"
  ],
  [
    "2316",
    "楠梓電",
    "TW"
  ],
  [
    "2317",
    "鴻海",
    "TW"
  ],
  [
    "2324",
    "仁寶",
    "TW"
  ],
  [
    "2327",
    "國巨",
    "TW"
  ],
  [
    "2330",
    "台積電",
    "TW"
  ],
  [
    "2332",
    "友訊",
    "TW"
  ],
  [
    "2337",
    "旺宏",
    "TW"
  ],
  [
    "2344",
    "華邦電",
    "TW"
  ],
  [
    "2345",
    "智邦",
    "TW"
  ],
  [
    "2347",
    "聯強",
    "TW"
  ],
  [
    "2351",
    "順德",
    "TW"
  ],
  [
    "2353",
    "宏碁",
    "TW"
  ],
  [
    "2354",
    "鴻準",
    "TW"
  ],
  [
    "2356",
    "英業達",
    "TW"
  ],
  [
    "2357",
    "華碩",
    "TW"
  ],
  [
    "2359",
    "所羅門",
    "TW"
  ],
  [
    "2360",
    "致茂",
    "TW"
  ],
  [
    "2365",
    "昆盈",
    "TW"
  ],
  [
    "2368",
    "金像電",
    "TW"
  ],
  [
    "2374",
    "佳能",
    "TW"
  ],
  [
    "2376",
    "技嘉",
    "TW"
  ],
  [
    "2377",
    "微星",
    "TW"
  ],
  [
    "2379",
    "瑞昱",
    "TW"
  ],
  [
    "2382",
    "廣達",
    "TW"
  ],
  [
    "2383",
    "台光電",
    "TW"
  ],
  [
    "2388",
    "威盛",
    "TW"
  ],
  [
    "2395",
    "研華",
    "TW"
  ],
  [
    "2408",
    "南亞科",
    "TW"
  ],
  [
    "2409",
    "友達",
    "TW"
  ],
  [
    "2412",
    "中華電",
    "TW"
  ],
  [
    "2421",
    "建準",
    "TW"
  ],
  [
    "2426",
    "鼎元",
    "TW"
  ],
  [
    "2449",
    "京元電子",
    "TW"
  ],
  [
    "2451",
    "創見",
    "TW"
  ],
  [
    "2454",
    "聯發科",
    "TW"
  ],
  [
    "2458",
    "義隆",
    "TW"
  ],
  [
    "2464",
    "盟立",
    "TW"
  ],
  [
    "2471",
    "資通",
    "TW"
  ],
  [
    "2472",
    "立隆電",
    "TW"
  ],
  [
    "2474",
    "可成",
    "TW"
  ],
  [
    "2480",
    "敦陽科",
    "TW"
  ],
  [
    "2481",
    "強茂",
    "TW"
  ],
  [
    "2484",
    "希華",
    "TW"
  ],
  [
    "2486",
    "一詮",
    "TW"
  ],
  [
    "2489",
    "瑞軒",
    "TW"
  ],
  [
    "2501",
    "國建",
    "TW"
  ],
  [
    "2504",
    "國產",
    "TW"
  ],
  [
    "2548",
    "華固",
    "TW"
  ],
  [
    "2597",
    "潤弘",
    "TW"
  ],
  [
    "2603",
    "長榮",
    "TW"
  ],
  [
    "2609",
    "陽明",
    "TW"
  ],
  [
    "2610",
    "華航",
    "TW"
  ],
  [
    "2615",
    "萬海",
    "TW"
  ],
  [
    "2618",
    "長榮航",
    "TW"
  ],
  [
    "2851",
    "中再保",
    "TW"
  ],
  [
    "2881",
    "富邦金",
    "TW"
  ],
  [
    "2882",
    "國泰金",
    "TW"
  ],
  [
    "2884",
    "玉山金",
    "TW"
  ],
  [
    "2886",
    "兆豐金",
    "TW"
  ],
  [
    "2891",
    "中信金",
    "TW"
  ],
  [
    "3005",
    "神基",
    "TW"
  ],
  [
    "3008",
    "大立光",
    "TW"
  ],
  [
    "3010",
    "華立",
    "TW"
  ],
  [
    "3016",
    "嘉晶",
    "TW"
  ],
  [
    "3017",
    "奇鋐",
    "TW"
  ],
  [
    "3019",
    "亞光",
    "TW"
  ],
  [
    "3022",
    "威強電",
    "TW"
  ],
  [
    "3023",
    "信邦",
    "TW"
  ],
  [
    "3026",
    "禾伸堂",
    "TW"
  ],
  [
    "3029",
    "零壹",
    "TW"
  ],
  [
    "3030",
    "德律",
    "TW"
  ],
  [
    "3034",
    "聯詠",
    "TW"
  ],
  [
    "3035",
    "智原",
    "TW"
  ],
  [
    "3036",
    "文曄",
    "TW"
  ],
  [
    "3037",
    "欣興",
    "TW"
  ],
  [
    "3042",
    "晶技",
    "TW"
  ],
  [
    "3045",
    "台灣大",
    "TW"
  ],
  [
    "3048",
    "益登",
    "TW"
  ],
  [
    "3051",
    "力特",
    "TW"
  ],
  [
    "3055",
    "蔚華科",
    "TW"
  ],
  [
    "3081",
    "聯亞",
    "TWO"
  ],
  [
    "3088",
    "艾訊",
    "TWO"
  ],
  [
    "3131",
    "弘塑",
    "TWO"
  ],
  [
    "3135",
    "凌航",
    "TW"
  ],
  [
    "3147",
    "大綜",
    "TWO"
  ],
  [
    "3163",
    "波若威",
    "TWO"
  ],
  [
    "3189",
    "景碩",
    "TW"
  ],
  [
    "3207",
    "耀勝",
    "TWO"
  ],
  [
    "3211",
    "順達",
    "TWO"
  ],
  [
    "3221",
    "台嘉碩",
    "TWO"
  ],
  [
    "3227",
    "原相",
    "TWO"
  ],
  [
    "3231",
    "緯創",
    "TW"
  ],
  [
    "3260",
    "威剛",
    "TWO"
  ],
  [
    "3293",
    "鈊象",
    "TWO"
  ],
  [
    "3305",
    "昇貿",
    "TW"
  ],
  [
    "3324",
    "雙鴻",
    "TWO"
  ],
  [
    "3363",
    "上詮",
    "TWO"
  ],
  [
    "3379",
    "彬台",
    "TWO"
  ],
  [
    "3380",
    "明泰",
    "TW"
  ],
  [
    "3406",
    "玉晶光",
    "TW"
  ],
  [
    "3443",
    "創意",
    "TW"
  ],
  [
    "3450",
    "聯鈞",
    "TW"
  ],
  [
    "3481",
    "群創",
    "TW"
  ],
  [
    "3491",
    "昇達科",
    "TWO"
  ],
  [
    "3529",
    "力旺",
    "TWO"
  ],
  [
    "3532",
    "台勝科",
    "TW"
  ],
  [
    "3533",
    "嘉澤",
    "TW"
  ],
  [
    "3558",
    "神準",
    "TWO"
  ],
  [
    "3564",
    "其陽",
    "TWO"
  ],
  [
    "3583",
    "辛耘",
    "TW"
  ],
  [
    "3594",
    "磐儀",
    "TWO"
  ],
  [
    "3596",
    "智易",
    "TW"
  ],
  [
    "3645",
    "達邁",
    "TW"
  ],
  [
    "3653",
    "健策",
    "TW"
  ],
  [
    "3661",
    "世芯-KY",
    "TW"
  ],
  [
    "3665",
    "貿聯-KY",
    "TW"
  ],
  [
    "3685",
    "元創精密",
    "TWO"
  ],
  [
    "3702",
    "大聯大",
    "TW"
  ],
  [
    "3704",
    "合勤控",
    "TW"
  ],
  [
    "3706",
    "神達",
    "TW"
  ],
  [
    "3707",
    "漢磊",
    "TWO"
  ],
  [
    "3711",
    "日月光投控",
    "TW"
  ],
  [
    "3715",
    "定穎投控",
    "TW"
  ],
  [
    "3718",
    "中光電投控",
    "TWO"
  ],
  [
    "4105",
    "東洋",
    "TWO"
  ],
  [
    "4147",
    "中裕",
    "TWO"
  ],
  [
    "4174",
    "浩鼎",
    "TWO"
  ],
  [
    "4510",
    "高鋒",
    "TWO"
  ],
  [
    "4534",
    "慶騰",
    "TWO"
  ],
  [
    "4540",
    "全球傳動",
    "TW"
  ],
  [
    "4566",
    "時碩工業",
    "TW"
  ],
  [
    "4571",
    "鈞興-KY",
    "TW"
  ],
  [
    "4576",
    "大銀微系統",
    "TW"
  ],
  [
    "4590",
    "富田-創",
    "TW"
  ],
  [
    "4720",
    "德淵",
    "TW"
  ],
  [
    "4743",
    "合一",
    "TWO"
  ],
  [
    "4763",
    "材料*-KY",
    "TW"
  ],
  [
    "4764",
    "雙鍵",
    "TW"
  ],
  [
    "4904",
    "遠傳",
    "TW"
  ],
  [
    "4919",
    "新唐",
    "TW"
  ],
  [
    "4927",
    "泰鼎-KY",
    "TW"
  ],
  [
    "4938",
    "和碩",
    "TW"
  ],
  [
    "4939",
    "亞電",
    "TWO"
  ],
  [
    "4953",
    "緯致",
    "TWO"
  ],
  [
    "4958",
    "臻鼎-KY",
    "TW"
  ],
  [
    "4960",
    "誠美材",
    "TW"
  ],
  [
    "4961",
    "天鈺",
    "TW"
  ],
  [
    "4966",
    "譜瑞-KY",
    "TWO"
  ],
  [
    "4967",
    "十銓",
    "TW"
  ],
  [
    "4971",
    "IET-KY",
    "TWO"
  ],
  [
    "4979",
    "華星光",
    "TWO"
  ],
  [
    "4989",
    "榮科",
    "TW"
  ],
  [
    "4991",
    "環宇-KY",
    "TWO"
  ],
  [
    "5269",
    "祥碩",
    "TW"
  ],
  [
    "5274",
    "信驊",
    "TWO"
  ],
  [
    "5347",
    "世界",
    "TWO"
  ],
  [
    "5353",
    "台林",
    "TWO"
  ],
  [
    "5388",
    "中磊",
    "TW"
  ],
  [
    "5392",
    "能率",
    "TWO"
  ],
  [
    "5403",
    "中菲",
    "TWO"
  ],
  [
    "5439",
    "高技",
    "TWO"
  ],
  [
    "5483",
    "中美晶",
    "TWO"
  ],
  [
    "5490",
    "同亨",
    "TWO"
  ],
  [
    "6108",
    "競國",
    "TW"
  ],
  [
    "6116",
    "彩晶",
    "TW"
  ],
  [
    "6122",
    "擎邦",
    "TWO"
  ],
  [
    "6147",
    "頎邦",
    "TWO"
  ],
  [
    "6166",
    "凌華",
    "TW"
  ],
  [
    "6170",
    "統振",
    "TWO"
  ],
  [
    "6176",
    "瑞儀",
    "TW"
  ],
  [
    "6182",
    "合晶",
    "TWO"
  ],
  [
    "6183",
    "關貿",
    "TW"
  ],
  [
    "6187",
    "萬潤",
    "TWO"
  ],
  [
    "6196",
    "帆宣",
    "TW"
  ],
  [
    "6199",
    "天品",
    "TWO"
  ],
  [
    "6206",
    "飛捷",
    "TW"
  ],
  [
    "6207",
    "雷科",
    "TWO"
  ],
  [
    "6209",
    "今國光",
    "TW"
  ],
  [
    "6213",
    "聯茂",
    "TW"
  ],
  [
    "6214",
    "精誠",
    "TW"
  ],
  [
    "6215",
    "和椿",
    "TW"
  ],
  [
    "6217",
    "中探針",
    "TWO"
  ],
  [
    "6221",
    "晉泰",
    "TWO"
  ],
  [
    "6231",
    "系微",
    "TWO"
  ],
  [
    "6239",
    "力成",
    "TW"
  ],
  [
    "6245",
    "立端",
    "TWO"
  ],
  [
    "6257",
    "矽格",
    "TW"
  ],
  [
    "6263",
    "普萊德",
    "TWO"
  ],
  [
    "6269",
    "台郡",
    "TW"
  ],
  [
    "6271",
    "同欣電",
    "TW"
  ],
  [
    "6274",
    "台燿",
    "TWO"
  ],
  [
    "6277",
    "宏正",
    "TW"
  ],
  [
    "6282",
    "康舒",
    "TW"
  ],
  [
    "6285",
    "啟碁",
    "TW"
  ],
  [
    "6415",
    "矽力*-KY",
    "TW"
  ],
  [
    "6416",
    "瑞祺電通",
    "TW"
  ],
  [
    "6442",
    "光聖",
    "TW"
  ],
  [
    "6446",
    "藥華藥",
    "TW"
  ],
  [
    "6451",
    "訊芯-KY",
    "TW"
  ],
  [
    "6470",
    "宇智",
    "TWO"
  ],
  [
    "6472",
    "保瑞",
    "TW"
  ],
  [
    "6488",
    "環球晶",
    "TWO"
  ],
  [
    "6505",
    "台塑化",
    "TW"
  ],
  [
    "6515",
    "穎崴",
    "TW"
  ],
  [
    "6526",
    "達發",
    "TW"
  ],
  [
    "6531",
    "愛普*",
    "TW"
  ],
  [
    "6533",
    "晶心科",
    "TW"
  ],
  [
    "6535",
    "順藥",
    "TWO"
  ],
  [
    "6550",
    "北極星藥業-KY",
    "TW"
  ],
  [
    "6579",
    "研揚",
    "TW"
  ],
  [
    "6584",
    "南俊國際",
    "TWO"
  ],
  [
    "6588",
    "東典光電",
    "TWO"
  ],
  [
    "6590",
    "普鴻",
    "TWO"
  ],
  [
    "6614",
    "資拓宏宇",
    "TW"
  ],
  [
    "6669",
    "緯穎",
    "TW"
  ],
  [
    "6690",
    "安碁資訊",
    "TWO"
  ],
  [
    "6706",
    "惠特",
    "TW"
  ],
  [
    "6715",
    "嘉基",
    "TW"
  ],
  [
    "6753",
    "龍德造船",
    "TW"
  ],
  [
    "6770",
    "力積電",
    "TW"
  ],
  [
    "6782",
    "視陽",
    "TW"
  ],
  [
    "6789",
    "采鈺",
    "TW"
  ],
  [
    "6805",
    "富世達",
    "TW"
  ],
  [
    "6811",
    "宏碁資訊",
    "TWO"
  ],
  [
    "6830",
    "汎銓",
    "TW"
  ],
  [
    "6841",
    "長佳智能",
    "TWO"
  ],
  [
    "6865",
    "偉康科技",
    "TWO"
  ],
  [
    "6898",
    "程曦資訊",
    "TWO"
  ],
  [
    "6907",
    "雅特力-KY",
    "TWO"
  ],
  [
    "6922",
    "宸曜",
    "TWO"
  ],
  [
    "7710",
    "東擎科技",
    "TW"
  ],
  [
    "7714",
    "創泓科技",
    "TWO"
  ],
  [
    "7750",
    "新代",
    "TW"
  ],
  [
    "7765",
    "中華資安",
    "TW"
  ],
  [
    "7767",
    "仁大資訊",
    "TWO"
  ],
  [
    "7777",
    "能率亞洲",
    "TWO"
  ],
  [
    "7795",
    "長廣",
    "TW"
  ],
  [
    "7819",
    "精誠金融",
    "TWO"
  ],
  [
    "8021",
    "尖點",
    "TW"
  ],
  [
    "8028",
    "昇陽半導體",
    "TW"
  ],
  [
    "8039",
    "台虹",
    "TW"
  ],
  [
    "8043",
    "蜜望實",
    "TWO"
  ],
  [
    "8046",
    "南電",
    "TW"
  ],
  [
    "8050",
    "廣積",
    "TWO"
  ],
  [
    "8069",
    "元太",
    "TWO"
  ],
  [
    "8071",
    "能率網通",
    "TWO"
  ],
  [
    "8076",
    "伍豐",
    "TWO"
  ],
  [
    "8096",
    "擎亞",
    "TWO"
  ],
  [
    "8150",
    "南茂",
    "TW"
  ],
  [
    "8210",
    "勤誠",
    "TW"
  ],
  [
    "8234",
    "新漢",
    "TWO"
  ],
  [
    "8261",
    "富鼎",
    "TW"
  ],
  [
    "8271",
    "宇瞻",
    "TW"
  ],
  [
    "8272",
    "全景軟體",
    "TWO"
  ],
  [
    "8299",
    "群聯",
    "TWO"
  ],
  [
    "8374",
    "羅昇",
    "TW"
  ],
  [
    "8415",
    "大國鋼",
    "TWO"
  ],
  [
    "8431",
    "匯鑽科",
    "TWO"
  ],
  [
    "8926",
    "台汽電",
    "TW"
  ],
  [
    "8932",
    "智通*",
    "TWO"
  ],
  [
    "8996",
    "高力",
    "TW"
  ],
  [
    "9802",
    "鈺齊-KY",
    "TW"
  ],
  [
    "9910",
    "豐泰",
    "TW"
  ],
  [
    "9921",
    "巨大",
    "TW"
  ],
  [
    "9933",
    "中鼎",
    "TW"
  ],
  [
    "9939",
    "宏全",
    "TW"
  ],
  [
    "9945",
    "潤泰新",
    "TW"
  ],
  [
    "9958",
    "世紀鋼",
    "TW"
  ]
]

US_UNIVERSE = [
  [
    "A",
    "Agilent Technologies"
  ],
  [
    "AAOI",
    "Applied Optoelectronics"
  ],
  [
    "AAPL",
    "Apple"
  ],
  [
    "ABBV",
    "AbbVie"
  ],
  [
    "ABNB",
    "Airbnb"
  ],
  [
    "ABT",
    "Abbott Laboratories"
  ],
  [
    "ACGL",
    "Arch Capital Group"
  ],
  [
    "ACN",
    "Accenture"
  ],
  [
    "ADBE",
    "Adobe Inc."
  ],
  [
    "ADI",
    "Analog Devices"
  ],
  [
    "ADM",
    "Archer Daniels Midland"
  ],
  [
    "ADP",
    "Automatic Data Processing"
  ],
  [
    "ADSK",
    "Autodesk"
  ],
  [
    "AEE",
    "Ameren"
  ],
  [
    "AEP",
    "American Electric Power"
  ],
  [
    "AFL",
    "Aflac"
  ],
  [
    "AIG",
    "American International Group"
  ],
  [
    "AIZ",
    "Assurant"
  ],
  [
    "AJG",
    "Arthur J. Gallagher & Co."
  ],
  [
    "AKAM",
    "Akamai Technologies"
  ],
  [
    "ALAB",
    "Astera Labs"
  ],
  [
    "ALB",
    "Albemarle Corporation"
  ],
  [
    "ALGN",
    "Align Technology"
  ],
  [
    "ALL",
    "Allstate"
  ],
  [
    "ALLE",
    "Allegion"
  ],
  [
    "ALNY",
    "Alnylam Pharma"
  ],
  [
    "AMAT",
    "Applied Materials"
  ],
  [
    "AMCR",
    "Amcor"
  ],
  [
    "AMD",
    "AMD"
  ],
  [
    "AME",
    "Ametek"
  ],
  [
    "AMGN",
    "Amgen"
  ],
  [
    "AMKR",
    "Amkor Tech"
  ],
  [
    "AMP",
    "Ameriprise Financial"
  ],
  [
    "AMT",
    "American Tower"
  ],
  [
    "AMZN",
    "Amazon"
  ],
  [
    "ANET",
    "Arista Networks"
  ],
  [
    "AON",
    "Aon plc"
  ],
  [
    "AOS",
    "A. O. Smith"
  ],
  [
    "APA",
    "APA Corporation"
  ],
  [
    "APD",
    "Air Products"
  ],
  [
    "APH",
    "Amphenol"
  ],
  [
    "APO",
    "Apollo Global Management"
  ],
  [
    "APP",
    "AppLovin"
  ],
  [
    "APTV",
    "Aptiv"
  ],
  [
    "ARE",
    "Alexandria Real Estate Equities"
  ],
  [
    "ARES",
    "Ares Management"
  ],
  [
    "ARM",
    "Arm Holdings"
  ],
  [
    "ASML",
    "ASML 艾司摩爾"
  ],
  [
    "ASTS",
    "AST SpaceMobile"
  ],
  [
    "ASX",
    "日月光 ADR"
  ],
  [
    "ATO",
    "Atmos Energy"
  ],
  [
    "AVGO",
    "Broadcom"
  ],
  [
    "AVY",
    "Avery Dennison"
  ],
  [
    "AWK",
    "American Water Works"
  ],
  [
    "AXON",
    "Axon Enterprise"
  ],
  [
    "AXP",
    "American Express"
  ],
  [
    "AXTI",
    "AXT Inc."
  ],
  [
    "AZO",
    "AutoZone"
  ],
  [
    "BA",
    "Boeing"
  ],
  [
    "BABA",
    "BABA"
  ],
  [
    "BAC",
    "Bank of America"
  ],
  [
    "BALL",
    "Ball Corporation"
  ],
  [
    "BAX",
    "Baxter International"
  ],
  [
    "BBY",
    "Best Buy"
  ],
  [
    "BDX",
    "Becton Dickinson"
  ],
  [
    "BE",
    "Bloom Energy"
  ],
  [
    "BEN",
    "Franklin Resources"
  ],
  [
    "BF-B",
    "Brown–Forman"
  ],
  [
    "BG",
    "Bunge Global"
  ],
  [
    "BIIB",
    "Biogen"
  ],
  [
    "BKNG",
    "Booking Holdings"
  ],
  [
    "BKR",
    "Baker Hughes"
  ],
  [
    "BLK",
    "BlackRock"
  ],
  [
    "BMY",
    "Bristol Myers Squibb"
  ],
  [
    "BNY",
    "BNY Mellon"
  ],
  [
    "BR",
    "Broadridge Financial Solutions"
  ],
  [
    "BRK-B",
    "Berkshire Hathaway"
  ],
  [
    "BRO",
    "Brown & Brown"
  ],
  [
    "BSX",
    "Boston Scientific"
  ],
  [
    "BX",
    "Blackstone Inc."
  ],
  [
    "BXP",
    "BXP, Inc."
  ],
  [
    "C",
    "Citigroup"
  ],
  [
    "CAH",
    "Cardinal Health"
  ],
  [
    "CARR",
    "Carrier Global"
  ],
  [
    "CASY",
    "Casey's"
  ],
  [
    "CAT",
    "Caterpillar Inc."
  ],
  [
    "CB",
    "Chubb Limited"
  ],
  [
    "CBOE",
    "Cboe Global Markets"
  ],
  [
    "CBRE",
    "CBRE Group"
  ],
  [
    "CCEP",
    "Coca-Cola Europacific"
  ],
  [
    "CCI",
    "Crown Castle"
  ],
  [
    "CCL",
    "Carnival Corporation"
  ],
  [
    "CDNS",
    "Cadence Design Systems"
  ],
  [
    "CDW",
    "CDW Corporation"
  ],
  [
    "CEG",
    "Constellation Energy"
  ],
  [
    "CF",
    "CF Industries"
  ],
  [
    "CFG",
    "Citizens Financial Group"
  ],
  [
    "CHD",
    "Church & Dwight"
  ],
  [
    "CHRW",
    "C.H. Robinson"
  ],
  [
    "CHTR",
    "Charter Communications"
  ],
  [
    "CI",
    "Cigna"
  ],
  [
    "CIEN",
    "Ciena"
  ],
  [
    "CINF",
    "Cincinnati Financial"
  ],
  [
    "CL",
    "Colgate-Palmolive"
  ],
  [
    "CLS",
    "Celestica"
  ],
  [
    "CLX",
    "Clorox"
  ],
  [
    "CMCSA",
    "Comcast"
  ],
  [
    "CME",
    "CME Group"
  ],
  [
    "CMG",
    "Chipotle Mexican Grill"
  ],
  [
    "CMI",
    "Cummins"
  ],
  [
    "CMS",
    "CMS Energy"
  ],
  [
    "CNC",
    "Centene Corporation"
  ],
  [
    "CNP",
    "CenterPoint Energy"
  ],
  [
    "COF",
    "Capital One"
  ],
  [
    "COHR",
    "Coherent"
  ],
  [
    "COIN",
    "Coinbase"
  ],
  [
    "COO",
    "Cooper Companies (The)"
  ],
  [
    "COP",
    "ConocoPhillips"
  ],
  [
    "COR",
    "Cencora"
  ],
  [
    "COST",
    "Costco"
  ],
  [
    "CPAY",
    "Corpay"
  ],
  [
    "CPRT",
    "Copart"
  ],
  [
    "CPT",
    "Camden Property Trust"
  ],
  [
    "CRDO",
    "Credo Technology"
  ],
  [
    "CRH",
    "CRH plc"
  ],
  [
    "CRL",
    "Charles River Laboratories"
  ],
  [
    "CRM",
    "Salesforce"
  ],
  [
    "CRWD",
    "CrowdStrike"
  ],
  [
    "CRWV",
    "CoreWeave"
  ],
  [
    "CSCO",
    "Cisco"
  ],
  [
    "CSGP",
    "CoStar Group"
  ],
  [
    "CSX",
    "CSX Corporation"
  ],
  [
    "CTAS",
    "Cintas"
  ],
  [
    "CTSH",
    "Cognizant"
  ],
  [
    "CVNA",
    "Carvana"
  ],
  [
    "CVS",
    "CVS Health"
  ],
  [
    "CVX",
    "Chevron Corporation"
  ],
  [
    "D",
    "Dominion Energy"
  ],
  [
    "DAL",
    "Delta Air Lines"
  ],
  [
    "DASH",
    "DoorDash"
  ],
  [
    "DD",
    "DuPont"
  ],
  [
    "DDOG",
    "Datadog"
  ],
  [
    "DE",
    "Deere & Company"
  ],
  [
    "DECK",
    "Deckers Brands"
  ],
  [
    "DELL",
    "Dell Technologies"
  ],
  [
    "DG",
    "Dollar General"
  ],
  [
    "DGX",
    "Quest Diagnostics"
  ],
  [
    "DHI",
    "D. R. Horton"
  ],
  [
    "DHR",
    "Danaher Corporation"
  ],
  [
    "DIS",
    "Walt Disney Company (The)"
  ],
  [
    "DLR",
    "Digital Realty"
  ],
  [
    "DLTR",
    "Dollar Tree"
  ],
  [
    "DOC",
    "Healthpeak Properties"
  ],
  [
    "DOV",
    "Dover Corporation"
  ],
  [
    "DOW",
    "Dow Inc."
  ],
  [
    "DPZ",
    "Domino's"
  ],
  [
    "DRI",
    "Darden Restaurants"
  ],
  [
    "DTE",
    "DTE Energy"
  ],
  [
    "DUK",
    "Duke Energy"
  ],
  [
    "DVA",
    "DaVita"
  ],
  [
    "DVN",
    "Devon Energy"
  ],
  [
    "DXCM",
    "Dexcom"
  ],
  [
    "EBAY",
    "eBay Inc."
  ],
  [
    "ECHO",
    "EchoStar"
  ],
  [
    "ECL",
    "Ecolab"
  ],
  [
    "ED",
    "Consolidated Edison"
  ],
  [
    "EFX",
    "Equifax"
  ],
  [
    "EG",
    "Everest Group"
  ],
  [
    "EIX",
    "Edison International"
  ],
  [
    "EL",
    "Estée Lauder Companies (The)"
  ],
  [
    "ELV",
    "Elevance Health"
  ],
  [
    "EME",
    "Emcor"
  ],
  [
    "EMR",
    "Emerson Electric"
  ],
  [
    "ENTG",
    "Entegris"
  ],
  [
    "EOG",
    "EOG Resources"
  ],
  [
    "EQIX",
    "Equinix"
  ],
  [
    "EQT",
    "EQT Corporation"
  ],
  [
    "ERIE",
    "Erie Indemnity"
  ],
  [
    "ES",
    "Eversource Energy"
  ],
  [
    "ESS",
    "Essex Property Trust"
  ],
  [
    "ETN",
    "Eaton Corporation"
  ],
  [
    "ETR",
    "Entergy"
  ],
  [
    "EVRG",
    "Evergy"
  ],
  [
    "EW",
    "Edwards Lifesciences"
  ],
  [
    "EXC",
    "Exelon"
  ],
  [
    "EXE",
    "Expand Energy"
  ],
  [
    "EXPD",
    "Expeditors International"
  ],
  [
    "EXPE",
    "Expedia Group"
  ],
  [
    "EXR",
    "Extra Space Storage"
  ],
  [
    "F",
    "Ford Motor Company"
  ],
  [
    "FANG",
    "Diamondback Energy"
  ],
  [
    "FAST",
    "Fastenal"
  ],
  [
    "FCX",
    "Freeport-McMoRan"
  ],
  [
    "FDS",
    "FactSet"
  ],
  [
    "FDX",
    "FedEx"
  ],
  [
    "FDXF",
    "FedEx Freight"
  ],
  [
    "FE",
    "FirstEnergy"
  ],
  [
    "FERG",
    "Ferguson Enterprises"
  ],
  [
    "FFIV",
    "F5, Inc."
  ],
  [
    "FICO",
    "Fair Isaac"
  ],
  [
    "FIS",
    "Fidelity National Information Services"
  ],
  [
    "FISV",
    "Fiserv"
  ],
  [
    "FITB",
    "Fifth Third Bancorp"
  ],
  [
    "FIX",
    "Comfort Systems USA"
  ],
  [
    "FLEX",
    "Flex Ltd."
  ],
  [
    "FN",
    "Fabrinet"
  ],
  [
    "FOX",
    "Fox Corporation (Class B)"
  ],
  [
    "FOXA",
    "Fox Corporation (Class A)"
  ],
  [
    "FRT",
    "Federal Realty Investment Trust"
  ],
  [
    "FSLR",
    "First Solar"
  ],
  [
    "FTNT",
    "Fortinet"
  ],
  [
    "FTV",
    "Fortive"
  ],
  [
    "GD",
    "General Dynamics"
  ],
  [
    "GDDY",
    "GoDaddy"
  ],
  [
    "GE",
    "GE Aerospace"
  ],
  [
    "GEHC",
    "GE HealthCare"
  ],
  [
    "GEN",
    "Gen Digital"
  ],
  [
    "GEV",
    "GE Vernova"
  ],
  [
    "GFS",
    "GlobalFoundries"
  ],
  [
    "GILD",
    "Gilead Sciences"
  ],
  [
    "GIS",
    "General Mills"
  ],
  [
    "GL",
    "Globe Life"
  ],
  [
    "GLW",
    "Corning Inc."
  ],
  [
    "GM",
    "General Motors"
  ],
  [
    "GNRC",
    "Generac"
  ],
  [
    "GOOG",
    "Alphabet Inc. (Class C)"
  ],
  [
    "GOOGL",
    "Alphabet"
  ],
  [
    "GPC",
    "Genuine Parts Company"
  ],
  [
    "GPN",
    "Global Payments"
  ],
  [
    "GRMN",
    "Garmin"
  ],
  [
    "GS",
    "Goldman Sachs"
  ],
  [
    "GWW",
    "W. W. Grainger"
  ],
  [
    "HAL",
    "Halliburton"
  ],
  [
    "HAS",
    "Hasbro"
  ],
  [
    "HBAN",
    "Huntington Bancshares"
  ],
  [
    "HCA",
    "HCA Healthcare"
  ],
  [
    "HD",
    "Home Depot (The)"
  ],
  [
    "HIG",
    "Hartford (The)"
  ],
  [
    "HII",
    "Huntington Ingalls Industries"
  ],
  [
    "HLT",
    "Hilton Worldwide"
  ],
  [
    "HON",
    "Honeywell Technologies"
  ],
  [
    "HONA",
    "Honeywell Aerospace"
  ],
  [
    "HOOD",
    "Robinhood Markets"
  ],
  [
    "HPE",
    "Hewlett Packard Enterprise"
  ],
  [
    "HPQ",
    "HP Inc."
  ],
  [
    "HRL",
    "Hormel Foods"
  ],
  [
    "HSIC",
    "Henry Schein"
  ],
  [
    "HST",
    "Host Hotels & Resorts"
  ],
  [
    "HSY",
    "Hershey Company (The)"
  ],
  [
    "HUBB",
    "Hubbell Incorporated"
  ],
  [
    "HUBS",
    "HUBS"
  ],
  [
    "HUM",
    "Humana"
  ],
  [
    "HWM",
    "Howmet Aerospace"
  ],
  [
    "IBKR",
    "Interactive Brokers"
  ],
  [
    "IBM",
    "IBM"
  ],
  [
    "ICE",
    "Intercontinental Exchange"
  ],
  [
    "IDXX",
    "Idexx Laboratories"
  ],
  [
    "IEX",
    "IDEX Corporation"
  ],
  [
    "IFF",
    "International Flavors & Fragrances"
  ],
  [
    "ILMN",
    "Illumina, Inc."
  ],
  [
    "INCY",
    "Incyte"
  ],
  [
    "INSM",
    "Insmed"
  ],
  [
    "INTC",
    "Intel"
  ],
  [
    "INTU",
    "Intuit"
  ],
  [
    "INVH",
    "Invitation Homes"
  ],
  [
    "IONQ",
    "IONQ"
  ],
  [
    "IP",
    "International Paper"
  ],
  [
    "IQV",
    "IQVIA"
  ],
  [
    "IR",
    "Ingersoll Rand"
  ],
  [
    "IRM",
    "Iron Mountain"
  ],
  [
    "ISRG",
    "Intuitive Surgical"
  ],
  [
    "IT",
    "Gartner"
  ],
  [
    "ITW",
    "Illinois Tool Works"
  ],
  [
    "IVZ",
    "Invesco"
  ],
  [
    "J",
    "Jacobs Solutions"
  ],
  [
    "JBHT",
    "J.B. Hunt"
  ],
  [
    "JBL",
    "Jabil"
  ],
  [
    "JCI",
    "Johnson Controls"
  ],
  [
    "JKHY",
    "Jack Henry & Associates"
  ],
  [
    "JNJ",
    "Johnson & Johnson"
  ],
  [
    "JPM",
    "JPMorgan Chase"
  ],
  [
    "KDP",
    "Keurig Dr Pepper"
  ],
  [
    "KEY",
    "KeyCorp"
  ],
  [
    "KEYS",
    "Keysight Technologies"
  ],
  [
    "KHC",
    "Kraft Heinz"
  ],
  [
    "KIM",
    "Kimco Realty"
  ],
  [
    "KKR",
    "KKR & Co."
  ],
  [
    "KLAC",
    "KLA Corporation"
  ],
  [
    "KMB",
    "Kimberly-Clark"
  ],
  [
    "KMI",
    "Kinder Morgan"
  ],
  [
    "KO",
    "Coca-Cola Company (The)"
  ],
  [
    "KR",
    "Kroger"
  ],
  [
    "L",
    "Loews Corporation"
  ],
  [
    "LDOS",
    "Leidos"
  ],
  [
    "LEN",
    "Lennar"
  ],
  [
    "LH",
    "Labcorp"
  ],
  [
    "LHX",
    "L3Harris"
  ],
  [
    "LII",
    "Lennox International"
  ],
  [
    "LIN",
    "Linde plc"
  ],
  [
    "LITE",
    "Lumentum"
  ],
  [
    "LLY",
    "Lilly (Eli)"
  ],
  [
    "LMT",
    "Lockheed Martin"
  ],
  [
    "LNT",
    "Alliant Energy"
  ],
  [
    "LOW",
    "Lowe's"
  ],
  [
    "LRCX",
    "Lam Research"
  ],
  [
    "LSCC",
    "Lattice Semi"
  ],
  [
    "LULU",
    "Lululemon Athletica"
  ],
  [
    "LUV",
    "Southwest Airlines"
  ],
  [
    "LVS",
    "Las Vegas Sands"
  ],
  [
    "LYB",
    "LyondellBasell"
  ],
  [
    "LYV",
    "Live Nation Entertainment"
  ],
  [
    "MA",
    "Mastercard"
  ],
  [
    "MAA",
    "Mid-America Apartment Communities"
  ],
  [
    "MAR",
    "Marriott International"
  ],
  [
    "MAS",
    "Masco"
  ],
  [
    "MCD",
    "McDonald's"
  ],
  [
    "MCHP",
    "Microchip Technology"
  ],
  [
    "MCK",
    "McKesson"
  ],
  [
    "MCO",
    "Moody's Corporation"
  ],
  [
    "MDB",
    "MDB"
  ],
  [
    "MDLZ",
    "Mondelez International"
  ],
  [
    "MDT",
    "Medtronic"
  ],
  [
    "MELI",
    "MercadoLibre"
  ],
  [
    "MET",
    "MetLife"
  ],
  [
    "META",
    "Meta"
  ],
  [
    "MGM",
    "MGM Resorts"
  ],
  [
    "MKC",
    "McCormick & Company"
  ],
  [
    "MLM",
    "Martin Marietta Materials"
  ],
  [
    "MMM",
    "3M"
  ],
  [
    "MNST",
    "Monster Beverage"
  ],
  [
    "MO",
    "Altria"
  ],
  [
    "MOD",
    "MOD"
  ],
  [
    "MOS",
    "Mosaic Company (The)"
  ],
  [
    "MPC",
    "Marathon Petroleum"
  ],
  [
    "MPWR",
    "Monolithic Power Systems"
  ],
  [
    "MRK",
    "Merck & Co."
  ],
  [
    "MRNA",
    "Moderna"
  ],
  [
    "MRSH",
    "Marsh McLennan"
  ],
  [
    "MRVL",
    "Marvell 邁威爾"
  ],
  [
    "MS",
    "Morgan Stanley"
  ],
  [
    "MSCI",
    "MSCI"
  ],
  [
    "MSFT",
    "Microsoft"
  ],
  [
    "MSI",
    "Motorola Solutions"
  ],
  [
    "MSTR",
    "Strategy"
  ],
  [
    "MTB",
    "M&T Bank"
  ],
  [
    "MTD",
    "Mettler Toledo"
  ],
  [
    "MTSI",
    "MACOM Tech"
  ],
  [
    "MU",
    "Micron"
  ],
  [
    "NBIS",
    "Nebius Group"
  ],
  [
    "NCLH",
    "Norwegian Cruise Line Holdings"
  ],
  [
    "NDAQ",
    "Nasdaq, Inc."
  ],
  [
    "NDSN",
    "Nordson Corporation"
  ],
  [
    "NEE",
    "NextEra Energy"
  ],
  [
    "NEM",
    "Newmont"
  ],
  [
    "NET",
    "NET"
  ],
  [
    "NFLX",
    "Netflix"
  ],
  [
    "NI",
    "NiSource"
  ],
  [
    "NKE",
    "Nike, Inc."
  ],
  [
    "NOC",
    "Northrop Grumman"
  ],
  [
    "NOW",
    "ServiceNow"
  ],
  [
    "NRG",
    "NRG Energy"
  ],
  [
    "NSC",
    "Norfolk Southern"
  ],
  [
    "NTAP",
    "NetApp"
  ],
  [
    "NTRS",
    "Northern Trust"
  ],
  [
    "NU",
    "NU"
  ],
  [
    "NUE",
    "Nucor"
  ],
  [
    "NVDA",
    "NVIDIA"
  ],
  [
    "NVR",
    "NVR, Inc."
  ],
  [
    "NWS",
    "News Corp (Class B)"
  ],
  [
    "NWSA",
    "News Corp (Class A)"
  ],
  [
    "NXPI",
    "NXP Semiconductors"
  ],
  [
    "O",
    "Realty Income"
  ],
  [
    "ODFL",
    "Old Dominion"
  ],
  [
    "OKE",
    "Oneok"
  ],
  [
    "OKLO",
    "Oklo"
  ],
  [
    "OKTA",
    "Okta, Inc."
  ],
  [
    "OMC",
    "Omnicom Group"
  ],
  [
    "ON",
    "ON Semiconductor"
  ],
  [
    "ONTO",
    "Onto Innovation"
  ],
  [
    "ORCL",
    "Oracle Corporation"
  ],
  [
    "ORLY",
    "O'Reilly Automotive"
  ],
  [
    "OTIS",
    "Otis Worldwide"
  ],
  [
    "OXY",
    "Occidental Petroleum"
  ],
  [
    "P",
    "Everpure"
  ],
  [
    "PANW",
    "Palo Alto Networks"
  ],
  [
    "PAYX",
    "Paychex"
  ],
  [
    "PCAR",
    "Paccar"
  ],
  [
    "PCG",
    "PG&E Corporation"
  ],
  [
    "PDD",
    "PDD Holdings"
  ],
  [
    "PEG",
    "Public Service Enterprise Group"
  ],
  [
    "PEP",
    "PepsiCo"
  ],
  [
    "PFE",
    "Pfizer"
  ],
  [
    "PFG",
    "Principal Financial Group"
  ],
  [
    "PG",
    "Procter & Gamble"
  ],
  [
    "PGR",
    "Progressive Corporation"
  ],
  [
    "PH",
    "Parker Hannifin"
  ],
  [
    "PHM",
    "PulteGroup"
  ],
  [
    "PKG",
    "Packaging Corporation of America"
  ],
  [
    "PLD",
    "Prologis"
  ],
  [
    "PLTR",
    "Palantir Technologies"
  ],
  [
    "PM",
    "Philip Morris International"
  ],
  [
    "PNC",
    "PNC Financial Services"
  ],
  [
    "PNR",
    "Pentair"
  ],
  [
    "PNW",
    "Pinnacle West Capital"
  ],
  [
    "PODD",
    "Insulet Corporation"
  ],
  [
    "PPG",
    "PPG Industries"
  ],
  [
    "PPL",
    "PPL Corporation"
  ],
  [
    "PRU",
    "Prudential Financial"
  ],
  [
    "PSA",
    "Public Storage"
  ],
  [
    "PSTG",
    "Pure Storage"
  ],
  [
    "PSX",
    "Phillips 66"
  ],
  [
    "PTC",
    "PTC Inc."
  ],
  [
    "PWR",
    "Quanta Services"
  ],
  [
    "PYPL",
    "PayPal"
  ],
  [
    "Q",
    "Qnity Electronics"
  ],
  [
    "QCOM",
    "Qualcomm"
  ],
  [
    "QQQ",
    "那指100 ETF (QQQ)"
  ],
  [
    "RBLX",
    "RBLX"
  ],
  [
    "RBRK",
    "RBRK"
  ],
  [
    "RCL",
    "Royal Caribbean Group"
  ],
  [
    "RDDT",
    "Reddit"
  ],
  [
    "REG",
    "Regency Centers"
  ],
  [
    "REGN",
    "Regeneron Pharmaceuticals"
  ],
  [
    "RF",
    "Regions Financial Corporation"
  ],
  [
    "RJF",
    "Raymond James Financial"
  ],
  [
    "RKLB",
    "Rocket Lab"
  ],
  [
    "RKT",
    "Rocket Companies"
  ],
  [
    "RL",
    "Ralph Lauren Corporation"
  ],
  [
    "RMBS",
    "Rambus"
  ],
  [
    "RMD",
    "ResMed"
  ],
  [
    "ROK",
    "Rockwell Automation"
  ],
  [
    "ROL",
    "Rollins, Inc."
  ],
  [
    "ROP",
    "Roper Technologies"
  ],
  [
    "ROST",
    "Ross Stores"
  ],
  [
    "RSG",
    "Republic Services"
  ],
  [
    "RTX",
    "RTX Corporation"
  ],
  [
    "RVTY",
    "Revvity"
  ],
  [
    "S",
    "S"
  ],
  [
    "SBAC",
    "SBA Communications"
  ],
  [
    "SBUX",
    "Starbucks"
  ],
  [
    "SCCO",
    "SCCO"
  ],
  [
    "SCHW",
    "Charles Schwab Corporation"
  ],
  [
    "SE",
    "SE"
  ],
  [
    "SHOP",
    "Shopify"
  ],
  [
    "SHW",
    "Sherwin-Williams"
  ],
  [
    "SITM",
    "SiTime"
  ],
  [
    "SJM",
    "J.M. Smucker Company (The)"
  ],
  [
    "SKYD",
    "Skydance"
  ],
  [
    "SLB",
    "Schlumberger"
  ],
  [
    "SMCI",
    "Supermicro"
  ],
  [
    "SMH",
    "半導體 ETF (SMH)"
  ],
  [
    "SN",
    "SharkNinja"
  ],
  [
    "SNA",
    "Snap-on"
  ],
  [
    "SNDK",
    "Sandisk"
  ],
  [
    "SNOW",
    "SNOW"
  ],
  [
    "SNPS",
    "Synopsys"
  ],
  [
    "SO",
    "Southern Company"
  ],
  [
    "SOFI",
    "SOFI"
  ],
  [
    "SOLV",
    "Solventum"
  ],
  [
    "SPG",
    "Simon Property Group"
  ],
  [
    "SPGI",
    "S&P Global"
  ],
  [
    "SPOT",
    "SPOT"
  ],
  [
    "SPY",
    "標普500 ETF (SPY)"
  ],
  [
    "SRE",
    "Sempra"
  ],
  [
    "STE",
    "Steris"
  ],
  [
    "STLD",
    "Steel Dynamics"
  ],
  [
    "STT",
    "State Street Corporation"
  ],
  [
    "STX",
    "Seagate Technology"
  ],
  [
    "STZ",
    "Constellation Brands"
  ],
  [
    "SW",
    "Smurfit Westrock"
  ],
  [
    "SWK",
    "Stanley Black & Decker"
  ],
  [
    "SWKS",
    "Skyworks Solutions"
  ],
  [
    "SYF",
    "Synchrony Financial"
  ],
  [
    "SYK",
    "Stryker Corporation"
  ],
  [
    "SYY",
    "Sysco"
  ],
  [
    "T",
    "AT&T"
  ],
  [
    "TDG",
    "TransDigm Group"
  ],
  [
    "TDY",
    "Teledyne Technologies"
  ],
  [
    "TEAM",
    "Atlassian"
  ],
  [
    "TEL",
    "TE Connectivity"
  ],
  [
    "TER",
    "Teradyne"
  ],
  [
    "TFC",
    "Truist Financial"
  ],
  [
    "TGT",
    "Target Corporation"
  ],
  [
    "TJX",
    "TJX Companies"
  ],
  [
    "TKO",
    "TKO Group Holdings"
  ],
  [
    "TMO",
    "Thermo Fisher Scientific"
  ],
  [
    "TMUS",
    "T-Mobile US"
  ],
  [
    "TPL",
    "Texas Pacific Land Corporation"
  ],
  [
    "TPR",
    "Tapestry, Inc."
  ],
  [
    "TRGP",
    "Targa Resources"
  ],
  [
    "TRI",
    "Thomson Reuters"
  ],
  [
    "TRMB",
    "Trimble Inc."
  ],
  [
    "TROW",
    "T. Rowe Price"
  ],
  [
    "TRV",
    "Travelers Companies (The)"
  ],
  [
    "TSCO",
    "Tractor Supply"
  ],
  [
    "TSLA",
    "Tesla, Inc."
  ],
  [
    "TSM",
    "TSMC ADR"
  ],
  [
    "TSN",
    "Tyson Foods"
  ],
  [
    "TT",
    "Trane Technologies"
  ],
  [
    "TTWO",
    "Take-Two Interactive"
  ],
  [
    "TWLO",
    "Twilio"
  ],
  [
    "TXN",
    "Texas Instruments"
  ],
  [
    "TXT",
    "Textron"
  ],
  [
    "TYL",
    "Tyler Technologies"
  ],
  [
    "UAL",
    "United Airlines Holdings"
  ],
  [
    "UBER",
    "Uber"
  ],
  [
    "UDR",
    "UDR, Inc."
  ],
  [
    "UHS",
    "Universal Health Services"
  ],
  [
    "ULTA",
    "Ulta Beauty"
  ],
  [
    "UMC",
    "聯電 ADR"
  ],
  [
    "UNH",
    "UnitedHealth Group"
  ],
  [
    "UNP",
    "Union Pacific Corporation"
  ],
  [
    "UPS",
    "United Parcel Service"
  ],
  [
    "URI",
    "United Rentals"
  ],
  [
    "USB",
    "U.S. Bancorp"
  ],
  [
    "V",
    "Visa Inc."
  ],
  [
    "VEEV",
    "Veeva Systems"
  ],
  [
    "VICI",
    "Vici Properties"
  ],
  [
    "VLO",
    "Valero Energy"
  ],
  [
    "VLTO",
    "Veralto"
  ],
  [
    "VMC",
    "Vulcan Materials Company"
  ],
  [
    "VMRK",
    "Vivmark Residential"
  ],
  [
    "VRSK",
    "Verisk Analytics"
  ],
  [
    "VRSN",
    "Verisign"
  ],
  [
    "VRT",
    "Vertiv 維諦"
  ],
  [
    "VRTX",
    "Vertex Pharmaceuticals"
  ],
  [
    "VST",
    "Vistra Corp."
  ],
  [
    "VTR",
    "Ventas"
  ],
  [
    "VTRS",
    "Viatris"
  ],
  [
    "VYLR",
    "Vylor"
  ],
  [
    "VZ",
    "Verizon"
  ],
  [
    "WAB",
    "Wabtec"
  ],
  [
    "WAT",
    "Waters Corporation"
  ],
  [
    "WDAY",
    "Workday, Inc."
  ],
  [
    "WDC",
    "Western Digital"
  ],
  [
    "WEC",
    "WEC Energy Group"
  ],
  [
    "WELL",
    "Welltower"
  ],
  [
    "WFC",
    "Wells Fargo"
  ],
  [
    "WM",
    "Waste Management"
  ],
  [
    "WMB",
    "Williams Companies"
  ],
  [
    "WMT",
    "Walmart"
  ],
  [
    "WRB",
    "W. R. Berkley Corporation"
  ],
  [
    "WSM",
    "Williams-Sonoma, Inc."
  ],
  [
    "WST",
    "West Pharmaceutical Services"
  ],
  [
    "WTW",
    "Willis Towers Watson"
  ],
  [
    "WY",
    "Weyerhaeuser"
  ],
  [
    "WYNN",
    "Wynn Resorts"
  ],
  [
    "XEL",
    "Xcel Energy"
  ],
  [
    "XOM",
    "ExxonMobil"
  ],
  [
    "XYL",
    "Xylem Inc."
  ],
  [
    "XYZ",
    "Block, Inc."
  ],
  [
    "YUM",
    "Yum! Brands"
  ],
  [
    "ZBH",
    "Zimmer Biomet"
  ],
  [
    "ZBRA",
    "Zebra Technologies"
  ],
  [
    "ZS",
    "Zscaler"
  ],
  [
    "ZTS",
    "Zoetis"
  ]
]
