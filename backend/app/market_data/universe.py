"""Initial Indian Market Universe: NSE/BSE Equities, Benchmark & Sector Indices."""

from typing import List
from app.market_data.base import InstrumentSpec


DEFAULT_EXCHANGES = [
    {
        "code": "NSE",
        "name": "National Stock Exchange of India",
        "country": "IN",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "open_time": "09:15",
        "close_time": "15:30",
    },
    {
        "code": "BSE",
        "name": "Bombay Stock Exchange",
        "country": "IN",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "open_time": "09:15",
        "close_time": "15:30",
    },
]

INDIAN_INSTRUMENTS: List[InstrumentSpec] = [
    # Benchmark & Sector Indices
    InstrumentSpec("NIFTY50", "NSE", "NIFTY 50 Index", "INDEX", "Index", "Broad Market", "NIFTY 50", base_price=24450.0, annual_vol=0.14),
    InstrumentSpec("NIFTYBANK", "NSE", "NIFTY Bank Index", "INDEX", "Banking", "Financial Services", "NIFTY BANK", base_price=52180.0, annual_vol=0.18),
    InstrumentSpec("NIFTYNEXT50", "NSE", "NIFTY Next 50 Index", "INDEX", "Index", "Large Cap", "NIFTY NEXT 50", base_price=69420.0, annual_vol=0.17),
    InstrumentSpec("NIFTYMIDCAP100", "NSE", "NIFTY Midcap 100 Index", "INDEX", "Index", "Mid Cap", "NIFTY MIDCAP", base_price=56890.0, annual_vol=0.20),
    InstrumentSpec("NIFTYIT", "NSE", "NIFTY IT Sector Index", "INDEX", "IT", "Technology", "Sector Index", base_price=43210.0, annual_vol=0.19),
    InstrumentSpec("NIFTYPHARMA", "NSE", "NIFTY Pharma Sector Index", "INDEX", "Pharma", "Pharmaceuticals", "Sector Index", base_price=22450.0, annual_vol=0.17),
    InstrumentSpec("NIFTYAUTO", "NSE", "NIFTY Auto Sector Index", "INDEX", "Automobile", "Automobiles", "Sector Index", base_price=24100.0, annual_vol=0.20),
    InstrumentSpec("NIFTYFMCG", "NSE", "NIFTY FMCG Sector Index", "INDEX", "FMCG", "Consumer Staples", "Sector Index", base_price=56200.0, annual_vol=0.16),
    InstrumentSpec("NIFTYMETAL", "NSE", "NIFTY Metal Sector Index", "INDEX", "Metals", "Metals & Mining", "Sector Index", base_price=9200.0, annual_vol=0.25),
    InstrumentSpec("SENSEX", "BSE", "S&P BSE SENSEX", "INDEX", "Index", "Broad Market", "SENSEX", base_price=80420.0, annual_vol=0.14),

    # NIFTY 50 & Sector Equities across Banking, IT, Pharma, Automobile, Energy, FMCG, Metals, Infrastructure, Realty
    InstrumentSpec("RELIANCE", "NSE", "Reliance Industries Ltd", "EQUITY", "Energy", "Oil & Gas Refining", "NIFTY 50", "INE002A01018", 1285.0, 0.23, 1740000.0),
    InstrumentSpec("ONGC", "NSE", "Oil & Natural Gas Corp Ltd", "EQUITY", "Energy", "Exploration & Production", "NIFTY 50", "INE213A01029", 265.0, 0.27, 333000.0),
    InstrumentSpec("NTPC", "NSE", "NTPC Ltd", "EQUITY", "Energy", "Power Generation", "NIFTY 50", "INE733E01010", 365.0, 0.24, 354000.0),
    InstrumentSpec("TCS", "NSE", "Tata Consultancy Services Ltd", "EQUITY", "IT", "IT Consulting", "NIFTY 50", "INE467B01029", 4120.0, 0.20, 1490000.0),
    InstrumentSpec("HDFCBANK", "NSE", "HDFC Bank Ltd", "EQUITY", "Banking", "Private Banks", "NIFTY 50,NIFTY BANK", "INE040A01034", 1745.0, 0.19, 1320000.0),
    InstrumentSpec("INFY", "NSE", "Infosys Ltd", "EQUITY", "IT", "IT Services", "NIFTY 50", "INE009A01021", 1890.0, 0.22, 785000.0),
    InstrumentSpec("ICICIBANK", "NSE", "ICICI Bank Ltd", "EQUITY", "Banking", "Private Banks", "NIFTY 50,NIFTY BANK", "INE090A01021", 1310.0, 0.21, 920000.0),
    InstrumentSpec("SBIN", "NSE", "State Bank of India", "EQUITY", "Banking", "Public Sector Banks", "NIFTY 50,NIFTY BANK", "INE062A01020", 835.0, 0.26, 745000.0),
    InstrumentSpec("BHARTIARTL", "NSE", "Bharti Airtel Ltd", "EQUITY", "Telecom", "Wireless Telecom", "NIFTY 50", "INE397D01024", 1625.0, 0.22, 925000.0),
    InstrumentSpec("ITC", "NSE", "ITC Ltd", "EQUITY", "FMCG", "Consumer Staples", "NIFTY 50", "INE154A01025", 478.0, 0.17, 598000.0),
    InstrumentSpec("LT", "NSE", "Larsen & Toubro Ltd", "EQUITY", "Infrastructure", "Engineering & Construction", "NIFTY 50", "INE018A01030", 3640.0, 0.24, 501000.0),
    InstrumentSpec("ADANIPORTS", "NSE", "Adani Ports & SEZ Ltd", "EQUITY", "Infrastructure", "Ports & Logistics", "NIFTY 50", "INE742F01042", 1240.0, 0.30, 268000.0),
    InstrumentSpec("TATAMOTORS", "NSE", "Tata Motors Ltd", "EQUITY", "Automobile", "Automobiles", "NIFTY 50", "INE155A01022", 812.0, 0.30, 299000.0),
    InstrumentSpec("MARUTI", "NSE", "Maruti Suzuki India Ltd", "EQUITY", "Automobile", "Passenger Vehicles", "NIFTY 50", "INE585B01010", 11800.0, 0.21, 371000.0),
    InstrumentSpec("M&M", "NSE", "Mahindra & Mahindra Ltd", "EQUITY", "Automobile", "Automobiles & Tractors", "NIFTY 50", "INE101A01026", 3020.0, 0.25, 375000.0),
    InstrumentSpec("SUNPHARMA", "NSE", "Sun Pharmaceutical Industries", "EQUITY", "Pharma", "Pharmaceuticals", "NIFTY 50", "INE044A01036", 1815.0, 0.21, 435000.0),
    InstrumentSpec("CIPLA", "NSE", "Cipla Ltd", "EQUITY", "Pharma", "Pharmaceuticals", "NIFTY 50", "INE059A01026", 1510.0, 0.22, 122000.0),
    InstrumentSpec("DRREDDY", "NSE", "Dr. Reddy's Laboratories Ltd", "EQUITY", "Pharma", "Pharmaceuticals", "NIFTY 50", "INE089A01031", 1260.0, 0.21, 105000.0),
    InstrumentSpec("AXISBANK", "NSE", "Axis Bank Ltd", "EQUITY", "Banking", "Private Banks", "NIFTY 50,NIFTY BANK", "INE238A01034", 1165.0, 0.24, 360000.0),
    InstrumentSpec("KOTAKBANK", "NSE", "Kotak Mahindra Bank Ltd", "EQUITY", "Banking", "Private Banks", "NIFTY 50,NIFTY BANK", "INE237A01028", 1785.0, 0.21, 354000.0),
    InstrumentSpec("HINDUNILVR", "NSE", "Hindustan Unilever Ltd", "EQUITY", "FMCG", "Personal Care", "NIFTY 50", "INE030A01027", 2420.0, 0.18, 568000.0),
    InstrumentSpec("BAJFINANCE", "NSE", "Bajaj Finance Ltd", "EQUITY", "Financial Services", "NBFC", "NIFTY 50", "INE296A01024", 6980.0, 0.27, 432000.0),
    InstrumentSpec("TATASTEEL", "NSE", "Tata Steel Ltd", "EQUITY", "Metals", "Iron & Steel", "NIFTY 50", "INE081A01020", 148.0, 0.31, 184000.0),
    InstrumentSpec("JSWSTEEL", "NSE", "JSW Steel Ltd", "EQUITY", "Metals", "Iron & Steel", "NIFTY 50", "INE019A01038", 960.0, 0.27, 235000.0),
    InstrumentSpec("HINDALCO", "NSE", "Hindalco Industries Ltd", "EQUITY", "Metals", "Aluminium & Copper", "NIFTY 50", "INE038A01020", 650.0, 0.29, 146000.0),
    InstrumentSpec("DLF", "NSE", "DLF Ltd", "EQUITY", "Realty", "Real Estate", "NIFTY NEXT 50", "INE271C01023", 820.0, 0.31, 203000.0),
    InstrumentSpec("GODREJPROP", "NSE", "Godrej Properties Ltd", "EQUITY", "Realty", "Real Estate", "NIFTY NEXT 50", "INE484J01027", 2750.0, 0.33, 83000.0),

    # NIFTY NEXT 50, NIFTY MIDCAP 100 & Liquid Small-Cap Expansion (Phase 11 Universe)
    InstrumentSpec("TRENT", "NSE", "Trent Ltd", "EQUITY", "Retail", "Apparel Retail", "NIFTY NEXT 50", "INE849A01020", 6720.0, 0.32, 238000.0),
    InstrumentSpec("HAL", "NSE", "Hindustan Aeronautics Ltd", "EQUITY", "Defence", "Aerospace & Defence", "NIFTY NEXT 50", "INE066F01020", 4290.0, 0.31, 286000.0),
    InstrumentSpec("BEL", "NSE", "Bharat Electronics Ltd", "EQUITY", "Defence", "Aerospace & Defence", "NIFTY 50", "INE263A01024", 295.0, 0.31, 215000.0),
    InstrumentSpec("VBL", "NSE", "Varun Beverages Ltd", "EQUITY", "FMCG", "Beverages", "NIFTY NEXT 50", "INE200M01039", 560.0, 0.30, 189000.0),
    InstrumentSpec("CHOLAFIN", "NSE", "Cholamandalam Investment & Finance", "EQUITY", "Financial Services", "NBFC", "NIFTY NEXT 50", "INE121A01024", 1320.0, 0.29, 111000.0),
    InstrumentSpec("TATAPOWER", "NSE", "Tata Power Company Ltd", "EQUITY", "Energy", "Power Utilities", "NIFTY NEXT 50", "INE245A01021", 410.0, 0.31, 131000.0),
    InstrumentSpec("ETERNAL", "NSE", "Eternal Ltd (formerly Zomato)", "EQUITY", "Consumer Tech", "Internet Platforms", "NIFTY 50", "INE758T01015", 240.0, 0.38, 225000.0),
    InstrumentSpec("PERSISTENT", "NSE", "Persistent Systems Ltd", "EQUITY", "IT", "IT Services", "NIFTY MIDCAP", "INE262H01021", 5840.0, 0.29, 91000.0),
    InstrumentSpec("DIXON", "NSE", "Dixon Technologies (India) Ltd", "EQUITY", "Consumer Durables", "Electronics Mfg", "NIFTY MIDCAP", "INE935N01020", 16240.0, 0.34, 97000.0),
    InstrumentSpec("COFORGE", "NSE", "Coforge Ltd", "EQUITY", "IT", "IT Services", "NIFTY MIDCAP", "INE591G01017", 7900.0, 0.31, 53000.0),
    InstrumentSpec("KPITTECH", "NSE", "KPIT Technologies Ltd", "EQUITY", "IT", "Automotive Software", "NIFTY MIDCAP", "INE04I401011", 1420.0, 0.35, 39000.0),
    InstrumentSpec("FEDERALBNK", "NSE", "Federal Bank Ltd", "EQUITY", "Banking", "Regional Banks", "NIFTY MIDCAP", "INE171A01029", 198.0, 0.28, 48000.0),
    InstrumentSpec("CDSL", "NSE", "Central Depository Services (India)", "EQUITY", "Financial Services", "Capital Markets", "SMALLCAP LIQUID", "INE736A01011", 1580.0, 0.36, 33000.0),
    InstrumentSpec("BSE", "NSE", "BSE Ltd", "EQUITY", "Financial Services", "Exchanges", "SMALLCAP LIQUID", "INE118H01025", 4600.0, 0.40, 62000.0),
    InstrumentSpec("MCX", "NSE", "Multi Commodity Exchange of India", "EQUITY", "Financial Services", "Exchanges", "SMALLCAP LIQUID", "INE745G01035", 5800.0, 0.37, 29500.0),
    InstrumentSpec("SUZLON", "NSE", "Suzlon Energy Ltd", "EQUITY", "Energy", "Renewables", "SMALLCAP LIQUID", "INE040H01021", 62.0, 0.45, 84000.0),
    InstrumentSpec("RELIANCE", "BSE", "Reliance Industries Ltd (BSE)", "EQUITY", "Energy", "Oil & Gas Refining", "SENSEX", "INE002A01018", 1285.2, 0.23, 1740000.0),
]


def get_instrument_spec(symbol: str, exchange: str = "NSE") -> InstrumentSpec | None:
    sym = symbol.upper()
    exch = exchange.upper()
    for item in INDIAN_INSTRUMENTS:
        if item.symbol == sym and item.exchange == exch:
            return item
    return None
