# -*- coding: utf-8 -*-
"""
美股（S&P 500 + Nasdaq 100 / SOX / AI 主流）與日股（日經 225 + AI 半導體材料主流）成分股池。
供 screener_engine.py 每日掃描使用，免依賴外部爬蟲，確保雲端排程穩定快速。
"""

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
    "SBAC",
    "SBA Communications"
  ],
  [
    "SBUX",
    "Starbucks"
  ],
  [
    "SCHW",
    "Charles Schwab Corporation"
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
    "SNPS",
    "Synopsys"
  ],
  [
    "SO",
    "Southern Company"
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

JP_UNIVERSE = [
  [
    "1332.T",
    "Nissui Corporation"
  ],
  [
    "1605.T",
    "Inpex Corp."
  ],
  [
    "1721.T",
    "Comsys Holdings Corp."
  ],
  [
    "1801.T",
    "Taisei Corp."
  ],
  [
    "1802.T",
    "Obayashi Corp."
  ],
  [
    "1803.T",
    "Shimizu Corp."
  ],
  [
    "1808.T",
    "Haseko Corp."
  ],
  [
    "1812.T",
    "Kajima Corp."
  ],
  [
    "1925.T",
    "Daiwa House Industry Co., Ltd."
  ],
  [
    "1928.T",
    "Sekisui House, Ltd."
  ],
  [
    "1963.T",
    "JGC Corporation"
  ],
  [
    "2002.T",
    "Nisshin Seifun Group Inc."
  ],
  [
    "2269.T",
    "Meiji Holdings Company, Limited"
  ],
  [
    "2282.T",
    "NH Foods Ltd."
  ],
  [
    "2413.T",
    "M3 Inc."
  ],
  [
    "2432.T",
    "Dena Co., Ltd."
  ],
  [
    "2501.T",
    "Sapporo Holdings Ltd."
  ],
  [
    "2502.T",
    "Asahi Group Holdings, Ltd."
  ],
  [
    "2503.T",
    "Kirin Holdings Co, Ltd"
  ],
  [
    "2768.T",
    "Sojitz Corp."
  ],
  [
    "2801.T",
    "Kikkoman Corp."
  ],
  [
    "2802.T",
    "Ajinomoto Co., Inc."
  ],
  [
    "2871.T",
    "Nichirei Corp."
  ],
  [
    "2914.T",
    "Japan Tobacco Inc."
  ],
  [
    "3086.T",
    "J. Front Retailing Co., Ltd."
  ],
  [
    "3092.T",
    "ZOZO Co., Ltd"
  ],
  [
    "3099.T",
    "Isetan Mitsukoshi Holdings Ltd."
  ],
  [
    "3110.T",
    "Nittobo (日東紡)"
  ],
  [
    "3289.T",
    "Tokyu Land Corp."
  ],
  [
    "3382.T",
    "Seven &amp; I Holdings Co., Ltd."
  ],
  [
    "3401.T",
    "Teijin Ltd."
  ],
  [
    "3402.T",
    "Toray Industries, Inc."
  ],
  [
    "3405.T",
    "Kuraray Co., Ltd."
  ],
  [
    "3407.T",
    "Asahi Kasei Corp."
  ],
  [
    "3436.T",
    "SUMCO 勝高"
  ],
  [
    "3659.T",
    "Nexon Co., Ltd."
  ],
  [
    "3697.T",
    "SHIFT Inc."
  ],
  [
    "3861.T",
    "Oji Holdings Corporation"
  ],
  [
    "4004.T",
    "Resonac 力森諾科"
  ],
  [
    "4005.T",
    "Sumitomo Chemical Co., Ltd."
  ],
  [
    "4021.T",
    "Nissan Chemical Industries, Ltd."
  ],
  [
    "4042.T",
    "Tosoh Corp."
  ],
  [
    "4043.T",
    "Tokuyama Corporation"
  ],
  [
    "4061.T",
    "Denka Co., Ltd."
  ],
  [
    "4062.T",
    "Ibiden (揖斐電)"
  ],
  [
    "4063.T",
    "Shin-Etsu Chem"
  ],
  [
    "4151.T",
    "Kyowa Hakko Kirin Co., Ltd."
  ],
  [
    "4183.T",
    "Mitsui Chemicals, Inc."
  ],
  [
    "4186.T",
    "東京應化工業 (TOK)"
  ],
  [
    "4188.T",
    "Mitsubishi Chemical Holdings Corp."
  ],
  [
    "4208.T",
    "Ube Industries, Ltd."
  ],
  [
    "4307.T",
    "Nomura Research Institute Ltd."
  ],
  [
    "4324.T",
    "Dentsu Inc."
  ],
  [
    "4385.T",
    "Mercari Inc."
  ],
  [
    "4452.T",
    "Kao Corp."
  ],
  [
    "4502.T",
    "Takeda Pharmaceutical Company Limited"
  ],
  [
    "4503.T",
    "Astellas Pharma Inc."
  ],
  [
    "4506.T",
    "Sumitomo Dainippon Pharma Co., Ltd."
  ],
  [
    "4507.T",
    "Shionogi &amp; Co., Ltd."
  ],
  [
    "4519.T",
    "Chugai Pharmaceutical Co., Ltd."
  ],
  [
    "4523.T",
    "Eisai Co., Ltd."
  ],
  [
    "4543.T",
    "Terumo Corp."
  ],
  [
    "4568.T",
    "Daiichi Sankyo Company, Limited"
  ],
  [
    "4578.T",
    "Otsuka Holdings Co., Ltd."
  ],
  [
    "4661.T",
    "Oriental Land Co., Ltd."
  ],
  [
    "4689.T",
    "LY Corporation"
  ],
  [
    "4704.T",
    "Trend Micro Inc."
  ],
  [
    "4751.T",
    "CyberAgent Inc."
  ],
  [
    "4755.T",
    "Rakuten Inc."
  ],
  [
    "4901.T",
    "Fujifilm Holdings Corp."
  ],
  [
    "4902.T",
    "Konica Minolta Holdings, Inc."
  ],
  [
    "4911.T",
    "Shiseido Co., Ltd."
  ],
  [
    "5019.T",
    "Idemitsu Kosan Co., Ltd"
  ],
  [
    "5020.T",
    "Eneos Holdings"
  ],
  [
    "5101.T",
    "The Yokohama Rubber Co., Ltd."
  ],
  [
    "5108.T",
    "Bridgestone Corp."
  ],
  [
    "5201.T",
    "AGC Inc."
  ],
  [
    "5214.T",
    "Nippon Electric Glass Co., Ltd."
  ],
  [
    "5233.T",
    "Taiheiyo Cement Corp."
  ],
  [
    "5301.T",
    "Tokai Carbon Co., Ltd."
  ],
  [
    "5332.T",
    "Toto Ltd."
  ],
  [
    "5333.T",
    "NGK Insulators, Ltd."
  ],
  [
    "5401.T",
    "Nippon Steel Corp."
  ],
  [
    "5406.T",
    "Kobe Steel, Ltd."
  ],
  [
    "5411.T",
    "JFE Holdings, Inc."
  ],
  [
    "5631.T",
    "The Japan Steel Works, Ltd."
  ],
  [
    "5706.T",
    "Mitsui Kinzoku (三井金屬)"
  ],
  [
    "5711.T",
    "Mitsubishi Materials Corp."
  ],
  [
    "5713.T",
    "Sumitomo Metal Mining Co., Ltd."
  ],
  [
    "5714.T",
    "Dowa Holdings Co., Ltd."
  ],
  [
    "5801.T",
    "Furukawa Electric (古河電工)"
  ],
  [
    "5802.T",
    "Sumitomo Electric (住友電工)"
  ],
  [
    "5803.T",
    "藤倉 (Fujikura)"
  ],
  [
    "5831.T",
    "Shizuoka Financial Group"
  ],
  [
    "6098.T",
    "Recruit Holdings Co., Ltd."
  ],
  [
    "6103.T",
    "Okuma Holdings, Inc."
  ],
  [
    "6113.T",
    "Amada Co. Ltd."
  ],
  [
    "6146.T",
    "Disco 迪思科"
  ],
  [
    "6178.T",
    "Japan Post Holdings Co., Ltd."
  ],
  [
    "6254.T",
    "野村微科學"
  ],
  [
    "6273.T",
    "SMC Corporation"
  ],
  [
    "6301.T",
    "Komatsu Ltd."
  ],
  [
    "6302.T",
    "Sumitomo Heavy Industries, Ltd."
  ],
  [
    "6305.T",
    "Hitachi Construction Machinery Co., Ltd."
  ],
  [
    "6315.T",
    "TOWA"
  ],
  [
    "6326.T",
    "Kubota Corp."
  ],
  [
    "6361.T",
    "Ebara Corp."
  ],
  [
    "6367.T",
    "Daikin Industries, Ltd."
  ],
  [
    "6471.T",
    "NSK Ltd."
  ],
  [
    "6472.T",
    "NTN Corp."
  ],
  [
    "6473.T",
    "JTEKT Corp."
  ],
  [
    "6479.T",
    "MinebeaMitsumi, Inc."
  ],
  [
    "6501.T",
    "Hitachi"
  ],
  [
    "6503.T",
    "Mitsubishi Electric Corp."
  ],
  [
    "6504.T",
    "Fuji Electric Co., Ltd."
  ],
  [
    "6506.T",
    "Yaskawa Electric Corporation, Limited"
  ],
  [
    "6526.T",
    "Socionext"
  ],
  [
    "6532.T",
    "Baycurrent Inc."
  ],
  [
    "6594.T",
    "Nidec"
  ],
  [
    "6645.T",
    "Omron Corp."
  ],
  [
    "6701.T",
    "NEC Corp."
  ],
  [
    "6702.T",
    "Fujitsu Ltd."
  ],
  [
    "6723.T",
    "Renesas Electronics"
  ],
  [
    "6724.T",
    "Seiko Epson Corp."
  ],
  [
    "6752.T",
    "Panasonic Corp."
  ],
  [
    "6753.T",
    "Sharp Corporation"
  ],
  [
    "6758.T",
    "Sony Group"
  ],
  [
    "6762.T",
    "TDK Corp."
  ],
  [
    "6770.T",
    "Alps Alpine Co., Ltd."
  ],
  [
    "6841.T",
    "Yokogawa Electric Corp."
  ],
  [
    "6857.T",
    "Advantest"
  ],
  [
    "6861.T",
    "Keyence"
  ],
  [
    "6871.T",
    "日本微電子 (Micronics)"
  ],
  [
    "6902.T",
    "Denso Corp."
  ],
  [
    "6920.T",
    "Lasertec 雷泰光電"
  ],
  [
    "6954.T",
    "FANUC Corp."
  ],
  [
    "6963.T",
    "Rohm Co., Ltd."
  ],
  [
    "6971.T",
    "Kyocera Corp."
  ],
  [
    "6976.T",
    "Taiyo Yuden Co., Ltd."
  ],
  [
    "6981.T",
    "Murata Manufacturing Co., Ltd."
  ],
  [
    "6988.T",
    "Nitto Denko"
  ],
  [
    "7004.T",
    "Kanadevia Corp."
  ],
  [
    "7011.T",
    "三菱重工"
  ],
  [
    "7012.T",
    "川崎重工"
  ],
  [
    "7013.T",
    "IHI"
  ],
  [
    "7186.T",
    "Yokohama Financial Group"
  ],
  [
    "7201.T",
    "Nissan Motor Co., Ltd."
  ],
  [
    "7202.T",
    "Isuzu Motors Ltd."
  ],
  [
    "7203.T",
    "Toyota"
  ],
  [
    "7211.T",
    "Mitsubishi Motors Corp."
  ],
  [
    "7261.T",
    "Mazda Motor Corp."
  ],
  [
    "7267.T",
    "Honda Motor Co., Ltd."
  ],
  [
    "7269.T",
    "Suzuki Motor Corp."
  ],
  [
    "7270.T",
    "Subaru Corp."
  ],
  [
    "7272.T",
    "Yamaha Motor Company, Ltd."
  ],
  [
    "7453.T",
    "Muji Co., Ltd"
  ],
  [
    "7532.T",
    "Pan Pacific International Holdings Corp."
  ],
  [
    "7731.T",
    "Nikon Corp."
  ],
  [
    "7733.T",
    "Olympus Corp."
  ],
  [
    "7735.T",
    "SCREEN 迪恩士"
  ],
  [
    "7741.T",
    "Hoya Corporation"
  ],
  [
    "7751.T",
    "Canon Inc."
  ],
  [
    "7752.T",
    "Ricoh Co., Ltd."
  ],
  [
    "7832.T",
    "Bandai Namco Holdings, Inc."
  ],
  [
    "7911.T",
    "Toppan Printing Co., Ltd."
  ],
  [
    "7912.T",
    "Dai Nippon Printing Co., Ltd."
  ],
  [
    "7951.T",
    "Yamaha Corporation"
  ],
  [
    "7974.T",
    "Nintendo Co., Ltd."
  ],
  [
    "8001.T",
    "Itochu Corp."
  ],
  [
    "8002.T",
    "Marubeni Corp."
  ],
  [
    "8015.T",
    "Toyota Tsusho Corp."
  ],
  [
    "8031.T",
    "Mitsui &amp; Co., Ltd."
  ],
  [
    "8035.T",
    "Tokyo Electron"
  ],
  [
    "8053.T",
    "Sumitomo Corp."
  ],
  [
    "8058.T",
    "Mitsubishi Corp."
  ],
  [
    "8233.T",
    "Takashimaya Co., Ltd."
  ],
  [
    "8252.T",
    "Marui Group Co., Ltd."
  ],
  [
    "8253.T",
    "Credit Saison Co., Ltd."
  ],
  [
    "8267.T",
    "Aeon Co., Ltd."
  ],
  [
    "8304.T",
    "Aozora Bank, Ltd."
  ],
  [
    "8306.T",
    "Mitsubishi UFJ"
  ],
  [
    "8308.T",
    "Resona Holdings, Inc."
  ],
  [
    "8309.T",
    "Sumitomo Mitsui Trust Holdings, Inc."
  ],
  [
    "8316.T",
    "Sumitomo Mitsui Financial Group, Inc."
  ],
  [
    "8331.T",
    "The Chiba Bank, Ltd."
  ],
  [
    "8354.T",
    "Fukuoka Financial Group, Inc."
  ],
  [
    "8411.T",
    "Mizuho Financial Group, Inc."
  ],
  [
    "8591.T",
    "Orix Co."
  ],
  [
    "8601.T",
    "Daiwa Securities Group Inc."
  ],
  [
    "8604.T",
    "Nomura Holdings, Inc."
  ],
  [
    "8630.T",
    "Sompo Holdings, Inc."
  ],
  [
    "8697.T",
    "Japan Exchange Group Inc."
  ],
  [
    "8725.T",
    "MS&amp;AD Insurance Group, Inc."
  ],
  [
    "8750.T",
    "Dai-ichi Life Insurance Company, Limited"
  ],
  [
    "8766.T",
    "Tokio Marine Holdings, Inc."
  ],
  [
    "8795.T",
    "T&amp;D Holdings, Inc."
  ],
  [
    "8801.T",
    "Mitsui Fudosan Co., Ltd"
  ],
  [
    "8802.T",
    "Mitsubishi Estate Co., Ltd."
  ],
  [
    "8804.T",
    "Tokyo Tatemono Co., Ltd."
  ],
  [
    "8830.T",
    "Sumitomo Realty &amp; Development Co., Ltd."
  ],
  [
    "9001.T",
    "Tobu Railway Co., Ltd."
  ],
  [
    "9005.T",
    "Tokyu Corp."
  ],
  [
    "9007.T",
    "Odakyu Electric Railway Co., Ltd."
  ],
  [
    "9008.T",
    "Keio Corp."
  ],
  [
    "9009.T",
    "Keisei Electric Railway Co., Ltd."
  ],
  [
    "9020.T",
    "East Japan Railway Company"
  ],
  [
    "9021.T",
    "West Japan Railway Company"
  ],
  [
    "9022.T",
    "Central Japan Railway Company"
  ],
  [
    "9064.T",
    "Yamato Holdings Co., Ltd."
  ],
  [
    "9101.T",
    "Nippon Yusen K.K."
  ],
  [
    "9104.T",
    "Mitsui O.S.K. Lines, Ltd."
  ],
  [
    "9107.T",
    "Kawasaki Kisen Kaisha, Ltd."
  ],
  [
    "9147.T",
    "Nippon Express Holdings Inc."
  ],
  [
    "9201.T",
    "Japan Airlines Co., Ltd."
  ],
  [
    "9202.T",
    "ANA Holdings Inc."
  ],
  [
    "9432.T",
    "Nippon Telegraph &amp; Telephone Corp."
  ],
  [
    "9433.T",
    "KDDI Corp."
  ],
  [
    "9434.T",
    "SoftBank Corp."
  ],
  [
    "9501.T",
    "Tokyo Electric Power Company Holdings, Incorporated"
  ],
  [
    "9502.T",
    "Chubu Electric Power Co., Inc."
  ],
  [
    "9503.T",
    "The Kansai Electric Power Co., Inc."
  ],
  [
    "9531.T",
    "Tokyo Gas Co., Ltd."
  ],
  [
    "9532.T",
    "Osaka Gas Co., Ltd."
  ],
  [
    "9602.T",
    "Toho Co., Ltd."
  ],
  [
    "9735.T",
    "Secom Co., Ltd."
  ],
  [
    "9766.T",
    "Konami Corp."
  ],
  [
    "9843.T",
    "Nitori Holdings Co., Ltd."
  ],
  [
    "9983.T",
    "Fast Retailing"
  ],
  [
    "9984.T",
    "SoftBank Group"
  ]
]

# 美股主流 ETF 清單（32 檔：[代號, 中文／英文名稱, 分類]），供每日「🏦 ETF 雷達」獨立掃描
US_ETF_UNIVERSE = [
  # 大盤指數
  ["SPY", "SPDR S&P 500 大盤", "大盤指數"],
  ["VOO", "Vanguard S&P 500", "大盤指數"],
  ["QQQ", "Invesco Nasdaq 100", "大盤指數"],
  ["VTI", "Vanguard 全美股市", "大盤指數"],
  ["IWM", "iShares 羅素2000小型股", "大盤指數"],
  ["DIA", "SPDR 道瓊工業30", "大盤指數"],
  ["VT", "Vanguard 全球股市", "大盤指數"],
  # 科技／半導體
  ["SMH", "VanEck 半導體 ETF", "科技/半導體"],
  ["SOXX", "iShares 費城半導體", "科技/半導體"],
  ["XLK", "SPDR 美國科技類股", "科技/半導體"],
  ["IGV", "iShares 美國軟體", "科技/半導體"],
  ["BOTZ", "Global X AI與機器人", "科技/半導體"],
  ["ARKK", "ARK 創新科技", "科技/半導體"],
  # 產業輪動
  ["XLF", "SPDR 金融類股", "產業輪動"],
  ["XLE", "SPDR 能源類股", "產業輪動"],
  ["XLV", "SPDR 醫療保健", "產業輪動"],
  ["XLI", "SPDR 工業類股", "產業輪動"],
  ["XLY", "SPDR 非必需消費", "產業輪動"],
  ["XLP", "SPDR 必需消費", "產業輪動"],
  ["XLU", "SPDR 公用事業", "產業輪動"],
  ["XLB", "SPDR 原物料類股", "產業輪動"],
  ["XLC", "SPDR 通訊服務", "產業輪動"],
  # 高股息／防禦
  ["SCHD", "Schwab 美國高股息成長", "高股息/防禦"],
  ["VIG", "Vanguard 股息成長", "高股息/防禦"],
  ["VYM", "Vanguard 美國高股息", "高股息/防禦"],
  ["JEPI", "JPM 低波動高息", "高股息/防禦"],
  # 債券／商品
  ["TLT", "iShares 20年期以上美債", "債券/商品"],
  ["IEF", "iShares 7–10年期美債", "債券/商品"],
  ["LQD", "iShares 投資等級公司債", "債券/商品"],
  ["HYG", "iShares 非投資等級債", "債券/商品"],
  ["GLD", "SPDR 黃金現貨", "債券/商品"],
  ["SLV", "iShares 白銀現貨", "債券/商品"],
]
