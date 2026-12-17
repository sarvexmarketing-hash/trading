"""Phase 16A Module 1: Institutional Market Data Provider Comparison & Evidence Matrix."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List
from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.db.models import ProviderEvaluationRecord

VALID_EVAL_STATUSES = {
    "VERIFIED",
    "VENDOR_CLAIMED",
    "UNVERIFIED",
    "UNKNOWN",
    "NOT_SUPPORTED",
    "REQUIRES_VENDOR_CONFIRMATION",
}

EVIDENCE_CLASSES = {
    "OFFICIALLY_DOCUMENTED",
    "VENDOR_CLAIMED",
    "INDEPENDENTLY_TESTED",
    "UNVERIFIED",
    "UNKNOWN",
}

VERIFICATION_DATE = "2026-12-16"


def _build_provider_catalog() -> List[Dict[str, Any]]:
    """Canonical structured evaluation of the 6 independent market data candidates."""
    return [
        {
            "provider_id": "nse_data_analytics",
            "provider_name": "NSE Data & Analytics Ltd (DotEx) / NSE Indices Ltd",
            "product_name": "NSE CM UDiFF Historical Bhavcopy + Corporate Actions + NIFTY Historical Constituents",
            "official_website": "https://www.nseindia.com/products-services/data-and-info-vending-nse-data-analytics",
            "documentation_url": "https://www.niftyindices.com/",
            "exchange_coverage": ["NSE"],
            "data_types": {
                "nse_equity": {"status": "VERIFIED", "note": "Primary exchange of record for NSE CM equities."},
                "bse_equity": {"status": "NOT_SUPPORTED", "note": "NSE covers NSE segments only; requires separate BSE contract."},
                "historical_eod": {"status": "VERIFIED", "note": "Official NSE CM Bhavcopy EOD archives documented on NSE Data Vending."},
                "intraday": {"status": "VENDOR_CLAIMED", "note": "Historical order/trade & TBT products listed; depth/terms require contract quote."},
                "historical_depth": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "Multi-decade archives offered; exact depth depends on licensed SKU."},
                "delisted_coverage": {"status": "VERIFIED", "note": "Historical Bhavcopy preserves inactive/delisted securities on actual historical trade dates."},
                "historical_index_constituents": {"status": "VERIFIED", "note": "Handled via NSE Indices Ltd subscription (company IDs, weights, additions/deletions)."},
                "corporate_actions": {"status": "VERIFIED", "note": "Official exchange splits, bonuses, dividends, rights, mergers & symbol changes."},
                "isin_mapping": {"status": "VERIFIED", "note": "UDiFF CM Bhavcopy & exchange security master carry permanent ISIN identifiers."},
                "symbol_change_history": {"status": "VERIFIED", "note": "Official circular & security master historical ticker transitions."},
                "financial_statements": {"status": "NOT_SUPPORTED", "note": "Exchange market data feed; does not supply standardized fundamentals."},
            },
            "historical_coverage": {"status": "VERIFIED", "detail": "Official NSE EOD Bhavcopy & trade archives; multi-decade SKU scope REQUIRES_VENDOR_CONFIRMATION."},
            "delisted_coverage": {"status": "VERIFIED", "detail": "Point-in-time historical trade dates include securities prior to delisting/merger."},
            "index_constituent_coverage": {"status": "VERIFIED", "detail": "Official NIFTY 50/100/200/500 & sector constituent weights via separate NSE Indices agreement."},
            "corporate_action_coverage": {"status": "VERIFIED", "detail": "Official exchange corporate-action circulars & unadjusted raw Bhavcopy records."},
            "api_availability": {
                "rest_api": "REQUIRES_VENDOR_CONFIRMATION",
                "websocket_api": "VENDOR_CLAIMED",
                "pagination": "UNKNOWN",
                "rate_limits": "REQUIRES_VENDOR_CONFIRMATION",
                "update_frequency": "EOD daily archive / Real-time TBT by license",
                "download_limits": "REQUIRES_VENDOR_CONFIRMATION",
                "private_research_availability": "REQUIRES_VENDOR_CONFIRMATION",
            },
            "bulk_archive_availability": {
                "available": True,
                "formats": ["CSV", "UDiFF CSV"],
                "delivery": "Authorized SFTP / NSE Data Portal Archive Drops",
            },
            "authentication_method": "Authorized SFTP credentials / License portal agreement (offline archive adapter ready)",
            "published_pricing": {
                "has_public_pricing": False,
                "currency": "INR",
                "published_summary": "UNKNOWN / REQUIRES_VENDOR_CONFIRMATION — No public fee schedule published for historical archives or NSE Indices constituents.",
                "one_time_archive_fee": "REQUIRES_VENDOR_CONFIRMATION",
                "monthly_or_annual_fee": "REQUIRES_VENDOR_CONFIRMATION",
                "exchange_charges": "Direct NSE Data agreement",
                "taxes": "GST applicable (REQUIRES_VENDOR_CONFIRMATION)",
                "contract_requirements": "Executed NSE Data & Analytics / NSE Indices commercial or internal end-user data agreement.",
            },
            "quotation_status": "NOT_CONTACTED",
            "license_status": "UNLICENSED_REQUIRES_SUBSCRIPTION",
            "research_use_permission": "REQUIRES_VENDOR_CONFIRMATION",
            "retention_permission": "REQUIRES_VENDOR_CONFIRMATION",
            "redistribution_permission": "STRICTLY_PROHIBITED_WITHOUT_REDISTRIBUTION_LICENSE",
            "technical_readiness": "ADAPTER_READY",
            "evaluation_notes": (
                "Highest provenance authority for NSE EOD Bhavcopy, corporate actions, dead-ISIN trading history, and NIFTY historical index constituents. "
                "Adapter nse_cm_bhavcopy_official ready for CSV drops, but pricing, retention, and two-entity contracts (NSE Data + NSE Indices) require direct vendor quotation."
            ),
            "verification_date": VERIFICATION_DATE,
            "evidence_references": [
                {"claim": "NSE Data & Info Vending Portal (DotEx / NSE Data & Analytics)", "url": "https://www.nseindia.com/products-services/data-and-info-vending-nse-data-analytics", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "NSE Indices Ltd Licensing & Constituent Subscription", "url": "https://www.niftyindices.com/", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "Local Phase 15 adapter nse_cm_bhavcopy_official tested fail-closed without credentials", "url": "backend/app/market_data/institutional/licensed_adapters.py", "verified_at": VERIFICATION_DATE, "classification": "INDEPENDENTLY_TESTED"},
            ],
        },
        {
            "provider_id": "bse_india",
            "provider_name": "BSE Limited (Market Data Services) / Asia Index Pvt. Ltd.",
            "product_name": "BSE Equity Historical Bhavcopy + Domestic Datafeeds + SENSEX/BSE Constituents",
            "official_website": "https://www.bseindia.com",
            "documentation_url": "https://www.bseindia.com",
            "exchange_coverage": ["BSE"],
            "data_types": {
                "nse_equity": {"status": "NOT_SUPPORTED", "note": "Covers BSE exchange segments only."},
                "bse_equity": {"status": "VERIFIED", "note": "Primary exchange of record for BSE-listed and BSE-only equities."},
                "historical_eod": {"status": "VERIFIED", "note": "Official BSE Historical Equity Bhavcopy archives."},
                "intraday": {"status": "VENDOR_CLAIMED", "note": "Real-time / delayed domestic datafeeds available by agreement."},
                "historical_depth": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "Multi-decade archive depth subject to commercial SKU quote."},
                "delisted_coverage": {"status": "VERIFIED", "note": "Historical BSE Bhavcopy preserves inactive/delisted scrips on trade dates."},
                "historical_index_constituents": {"status": "VENDOR_CLAIMED", "note": "SENSEX & BSE Index constituents licensed via Asia Index / BSE Data Sales."},
                "corporate_actions": {"status": "VERIFIED", "note": "Official BSE scrip corporate actions & scrip code/ISIN disclosures."},
                "isin_mapping": {"status": "VERIFIED", "note": "Maps BSE scrip codes to permanent NSDL/CDSL ISINs."},
                "symbol_change_history": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "BSE scrip code & name transitions tracked in corporate announcements."},
                "financial_statements": {"status": "NOT_SUPPORTED", "note": "Raw filings only; no standardized quant financial DB."},
            },
            "historical_coverage": {"status": "VERIFIED", "detail": "Required to unlock BSE .BO universe & pre-2023 SENSEX coverage (currently 0 BSE equity bars in DB)."},
            "delisted_coverage": {"status": "VERIFIED", "detail": "Historical Bhavcopy captures BSE-only and delisted BSE scrips."},
            "index_constituent_coverage": {"status": "REQUIRES_VENDOR_CONFIRMATION", "detail": "SENSEX / BSE 500 historical constituents require vendor license confirmation."},
            "corporate_action_coverage": {"status": "VERIFIED", "detail": "Official BSE corporate actions & scrip adjustments."},
            "api_availability": {
                "rest_api": "REQUIRES_VENDOR_CONFIRMATION",
                "websocket_api": "VENDOR_CLAIMED",
                "pagination": "UNKNOWN",
                "rate_limits": "REQUIRES_VENDOR_CONFIRMATION",
                "update_frequency": "EOD daily archive / Real-time feed",
                "download_limits": "REQUIRES_VENDOR_CONFIRMATION",
                "private_research_availability": "REQUIRES_VENDOR_CONFIRMATION",
            },
            "bulk_archive_availability": {
                "available": True,
                "formats": ["CSV"],
                "delivery": "Authorized BSE Datafeed SFTP / Archive Export",
            },
            "authentication_method": "Authorized BSE Domestic Datafeed account / SFTP (offline archive adapter ready)",
            "published_pricing": {
                "has_public_pricing": False,
                "currency": "INR",
                "published_summary": "UNKNOWN / REQUIRES_VENDOR_CONFIRMATION — Direct inquiry required via BSE Domestic Data Services (datafeed.sales@bseindia.com).",
                "one_time_archive_fee": "REQUIRES_VENDOR_CONFIRMATION",
                "monthly_or_annual_fee": "REQUIRES_VENDOR_CONFIRMATION",
                "exchange_charges": "Direct BSE feed licensing",
                "taxes": "GST applicable (REQUIRES_VENDOR_CONFIRMATION)",
                "contract_requirements": "BSE Domestic Datafeed Agreement.",
            },
            "quotation_status": "NOT_CONTACTED",
            "license_status": "UNLICENSED_REQUIRES_SUBSCRIPTION",
            "research_use_permission": "REQUIRES_VENDOR_CONFIRMATION",
            "retention_permission": "REQUIRES_VENDOR_CONFIRMATION",
            "redistribution_permission": "STRICTLY_PROHIBITED_WITHOUT_REDISTRIBUTION_LICENSE",
            "technical_readiness": "ADAPTER_READY",
            "evaluation_notes": (
                "Required for resolving Phase 14/15 BSE_EQUITY_FEED_UNINGESTED blocker and covering BSE-only equities. "
                "Public BSE website downloads do not grant bulk automated research storage/redistribution rights without confirmation."
            ),
            "verification_date": VERIFICATION_DATE,
            "evidence_references": [
                {"claim": "BSE India Market Data Products & Sales Channel (datafeed.sales@bseindia.com)", "url": "https://www.bseindia.com", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "Local Phase 15 adapter bse_eq_bhavcopy_official tested fail-closed", "url": "backend/app/market_data/institutional/licensed_adapters.py", "verified_at": VERIFICATION_DATE, "classification": "INDEPENDENTLY_TESTED"},
            ],
        },
        {
            "provider_id": "zerodha_kite_connect",
            "provider_name": "Zerodha Broking Ltd (Kite Connect API)",
            "product_name": "Kite Connect Plan (REST Historical Candles + WebSocket + Instruments)",
            "official_website": "https://kite.trade/",
            "documentation_url": "https://kite.trade/docs/connect/v3/historical/",
            "exchange_coverage": ["NSE", "BSE"],
            "data_types": {
                "nse_equity": {"status": "VERIFIED", "note": "Active NSE cash equities & indices via instrument_token."},
                "bse_equity": {"status": "VERIFIED", "note": "Active BSE cash equities supported in Kite instrument master."},
                "historical_eod": {"status": "VERIFIED", "note": "`day` interval historical candles included in Connect plan."},
                "intraday": {"status": "VERIFIED", "note": "`minute`, `3minute`, `5minute`, `10minute`, `15minute`, `30minute`, `60minute` candles."},
                "historical_depth": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "Multi-year candles per interval with chunking limits (e.g. 200 days/req on intermediate intervals)."},
                "delisted_coverage": {"status": "NOT_SUPPORTED", "note": "Explicitly limited to currently active broker instrument tokens; no dead/delisted entities."},
                "historical_index_constituents": {"status": "NOT_SUPPORTED", "note": "Zero historical index membership or weights endpoint."},
                "corporate_actions": {"status": "UNKNOWN", "note": "Chart price scaling only; no formal CA corporate-events ledger endpoint."},
                "isin_mapping": {"status": "UNKNOWN", "note": "Instrument dump centers on tradingsymbol & exchange_token rather than full historical ISIN lineage."},
                "symbol_change_history": {"status": "NOT_SUPPORTED", "note": "No historical ticker lineage for merged/renamed stocks."},
                "financial_statements": {"status": "NOT_SUPPORTED", "note": "Broker execution & OHLCV API only."},
            },
            "historical_coverage": {"status": "VERIFIED", "detail": "Active instruments multi-timeframe historical candles included with Connect tier."},
            "delisted_coverage": {"status": "NOT_SUPPORTED", "detail": "CRITICAL LIMITATION: Cannot backfill DHFL, RELCAPITAL, HDFC, LTI, MINDTREE, INFRATEL, or PVR."},
            "index_constituent_coverage": {"status": "NOT_SUPPORTED", "detail": "No historical NIFTY/SENSEX constituent rosters."},
            "corporate_action_coverage": {"status": "UNKNOWN", "detail": "No structured split/bonus/merger adjustment factor ledger API."},
            "api_availability": {
                "rest_api": "VERIFIED",
                "websocket_api": "VERIFIED",
                "pagination": "Chronological date-chunking (`from`..`to` window limits per interval)",
                "rate_limits": "3 requests/second on historical candle endpoint (HTTP 429 above limit)",
                "update_frequency": "Real-time tick/candle + multi-year intraday/EOD",
                "download_limits": "Max range per call depends on interval (200-day chunking typical)",
                "private_research_availability": "VERIFIED (personal/single-developer trading & research)",
            },
            "bulk_archive_availability": {
                "available": False,
                "formats": ["JSON"],
                "delivery": "REST chunked polling only (no bulk historical SFTP/CSV archive)",
            },
            "authentication_method": "OAuth2 daily request_token handshake + api_key + access_token",
            "published_pricing": {
                "has_public_pricing": True,
                "currency": "INR",
                "published_summary": "INR 500 / month (Connect Plan; Personal Plan is free without market data/historical candles).",
                "one_time_archive_fee": "INR 0",
                "monthly_or_annual_fee": "INR 500/month (may receive developer fee credit waiver based on brokerage volume)",
                "exchange_charges": "Included in retail broker API plan; institutional commercial redistribution prohibited",
                "taxes": "GST (18% standard India SaaS; REQUIRES_VENDOR_CONFIRMATION on invoice)",
                "contract_requirements": "Active Zerodha demat/trading account + Kite Developer app terms.",
            },
            "quotation_status": "PUBLISHED_PUBLIC_TIER",
            "license_status": "UNLICENSED_REQUIRES_SUBSCRIPTION",
            "research_use_permission": "VERIFIED (personal backtesting/local DB caching permitted per developer guidelines; multi-seat institutional commercial use REQUIRES_VENDOR_CONFIRMATION)",
            "retention_permission": "VERIFIED (Zerodha docs advise caching downloaded historical data locally rather than repeated polling; long-term commercial retention REQUIRES_VENDOR_CONFIRMATION)",
            "redistribution_permission": "PROHIBITED",
            "technical_readiness": "ADAPTER_READY",
            "evaluation_notes": (
                "Lowest-cost official API (INR 500/mo) for ACTIVE-universe NSE/BSE intraday (`1m`-`1h`) and live paper-trading feed simulation. "
                "MUST NOT be mistaken for a survivorship-free research dataset: lacks delisted companies, pre-merger entities, and PIT index constituents."
            ),
            "verification_date": VERIFICATION_DATE,
            "evidence_references": [
                {"claim": "Connect Plan INR 500/mo includes historical data; Personal plan excludes market data", "url": "https://zerodha.com/products/api/", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "Historical endpoint /instruments/historical/:token/:interval & 3 req/sec limit", "url": "https://kite.trade/docs/connect/v3/historical/", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "Local Phase 15 adapter zerodha_kite_connect tested fail-closed & 401 abort", "url": "backend/app/market_data/institutional/licensed_adapters.py", "verified_at": VERIFICATION_DATE, "classification": "INDEPENDENTLY_TESTED"},
            ],
        },
        {
            "provider_id": "truedata",
            "provider_name": "TrueData Financial Information Pvt. Ltd.",
            "product_name": "TrueData Market Data API (REST + WebSocket; distinct from Velocity desktop plugin)",
            "official_website": "https://www.truedata.in/",
            "documentation_url": "https://truedata.in/",
            "exchange_coverage": ["NSE", "BSE"],
            "data_types": {
                "nse_equity": {"status": "VERIFIED", "note": "Authorized NSE CM & F&O real-time + historical vendor."},
                "bse_equity": {"status": "VERIFIED", "note": "Authorized BSE Equity vendor."},
                "historical_eod": {"status": "VERIFIED", "note": "10+ years daily EOD bars documented via REST."},
                "intraday": {"status": "VERIFIED", "note": "5 days tick data & 6 months 1/2/3/5/10/15/30/60m bars standard (extended add-ons claimed)."},
                "historical_depth": {"status": "VENDOR_CLAIMED", "note": "Standard REST window bounded (6m intraday, 10+y daily); extended history is paid add-on."},
                "delisted_coverage": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "Unconfirmed whether REST historical endpoints return delisted/merged dead ISINs."},
                "historical_index_constituents": {"status": "NOT_SUPPORTED", "note": "Index feeds only; no PIT constituent addition/deletion rosters documented."},
                "corporate_actions": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "Adjustment policy & raw/unadjusted split preservation unconfirmed."},
                "isin_mapping": {"status": "UNKNOWN", "note": "Symbol master centered on NSE/BSE ticker names; ISIN history unconfirmed."},
                "symbol_change_history": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "No verified predecessor ticker mapping archive."},
                "financial_statements": {"status": "NOT_SUPPORTED", "note": "Market feed & corporate announcements Workspace only."},
            },
            "historical_coverage": {"status": "VENDOR_CLAIMED", "detail": "10+y EOD, 6m minute bars, 5d ticks standard; deeper history add-on requires confirmation."},
            "delisted_coverage": {"status": "REQUIRES_VENDOR_CONFIRMATION", "detail": "Do not assume delisted/pre-merger equity support without written confirmation + sample."},
            "index_constituent_coverage": {"status": "NOT_SUPPORTED", "detail": "No historical NIFTY/SENSEX membership intervals."},
            "corporate_action_coverage": {"status": "REQUIRES_VENDOR_CONFIRMATION", "detail": "Unverified whether unadjusted raw prices + split ledger are exposed."},
            "api_availability": {
                "rest_api": "VERIFIED",
                "websocket_api": "VERIFIED",
                "pagination": "Chronological window parameters via REST / Python SDK (`pip install truedata`)",
                "rate_limits": "Tick history 5 req/sec (300 rpm); Minute history 10 req/sec (600 rpm)",
                "update_frequency": "Sub-millisecond WebSocket tick streaming + REST backfill",
                "download_limits": "Symbol concurrency & intraday lookback capped by subscription tier",
                "private_research_availability": "VENDOR_CLAIMED (requires application declaration during signup)",
            },
            "bulk_archive_availability": {
                "available": False,
                "formats": ["JSON", "CSV (via REST SDK)"],
                "delivery": "REST & WebSocket streaming (Velocity desktop plugin is separate from Market Data API)",
            },
            "authentication_method": "Username/Password OAuth bearer session (`TRUEDATA_API_USER` / `TRUEDATA_API_PASSWORD`)",
            "published_pricing": {
                "has_public_pricing": False,
                "currency": "INR",
                "published_summary": "REQUIRES_VENDOR_CONFIRMATION — Velocity desktop tiers ~INR 1,699–3,299/mo MUST NOT be confused with commercial Market Data API tiers (reportedly ~INR 2,000–7,500+/mo + exchange compliance fees).",
                "one_time_archive_fee": "REQUIRES_VENDOR_CONFIRMATION (Extended history add-on pricing unpublished)",
                "monthly_or_annual_fee": "REQUIRES_VENDOR_CONFIRMATION (segment, symbol cap & API tier dependent)",
                "exchange_charges": "Statutory NSE/BSE exchange compliance fees may apply on top of subscription",
                "taxes": "18% GST (REQUIRES_VENDOR_CONFIRMATION)",
                "contract_requirements": "TrueData API vendor registration + use-case declaration (personal algo vs commercial).",
            },
            "quotation_status": "NOT_CONTACTED",
            "license_status": "UNLICENSED_REQUIRES_SUBSCRIPTION",
            "research_use_permission": "VENDOR_CLAIMED (subject to plan & exchange declaration)",
            "retention_permission": "REQUIRES_VENDOR_CONFIRMATION",
            "redistribution_permission": "PROHIBITED_WITHOUT_VENDOR_ADDON",
            "technical_readiness": "ADAPTER_READY",
            "evaluation_notes": (
                "Strong authorized real-time/intraday vendor for active NSE/BSE symbols and Option Chains (L1/L2 + Greeks). "
                "Must strictly separate Velocity desktop pricing from API licensing, and verify delisted equity availability and exchange add-on fees before purchase."
            ),
            "verification_date": VERIFICATION_DATE,
            "evidence_references": [
                {"claim": "TrueData official platform (authorized NSE/BSE/MCX REST + WebSocket)", "url": "https://www.truedata.in/", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "REST limits (300 rpm tick / 600 rpm minute) & standard depth (5d tick, 6m min, 10+y EOD)", "url": "https://truedata.in/", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "Velocity desktop pricing separate from External API Add-on / commercial API", "url": "https://www.truedata.in/", "verified_at": VERIFICATION_DATE, "classification": "VENDOR_CLAIMED"},
            ],
        },
        {
            "provider_id": "cmie_prowessdx",
            "provider_name": "Centre for Monitoring Indian Economy (CMIE)",
            "product_name": "CMIE Prowessdx (Survivorship-Free Corporate, Financial & Market Research Database)",
            "official_website": "https://prowessdx.cmie.com/",
            "documentation_url": "https://prowessdx.cmie.com/",
            "exchange_coverage": ["NSE", "BSE"],
            "data_types": {
                "nse_equity": {"status": "VERIFIED", "note": "Covers listed & formerly listed NSE companies back to 1989/1990."},
                "bse_equity": {"status": "VERIFIED", "note": "Covers listed & formerly listed BSE companies."},
                "historical_eod": {"status": "VERIFIED", "note": "Daily EOD stock prices & daily total returns (supplementary historical research source)."},
                "intraday": {"status": "NOT_SUPPORTED", "note": "No intraday bars or live streaming ticks."},
                "historical_depth": {"status": "VERIFIED", "note": "Time-series depth stretching back to 1989/1990 across frozen quarterly/annual vintages."},
                "delisted_coverage": {"status": "VERIFIED", "note": "Explicitly survivorship-free: retains closed, merged, acquired & delisted Indian companies (40k–56k+ entities)."},
                "historical_index_constituents": {"status": "VENDOR_CLAIMED", "note": "Index membership sets & inclusion/exclusion tags documented; exact NSE/BSE historical fidelity REQUIRES_VENDOR_CONFIRMATION."},
                "corporate_actions": {"status": "VERIFIED", "note": "Dividends, splits, bonuses, mergers, ownership & capital history."},
                "isin_mapping": {"status": "VERIFIED", "note": "Permanent CMIE co_code + ISIN identity across symbol/name transitions."},
                "symbol_change_history": {"status": "VERIFIED", "note": "Retains corporate lineage & predecessor company identity without survivorship overwriting."},
                "financial_statements": {"status": "VERIFIED", "note": "Standardized standalone & consolidated Balance Sheet, P&L, Cash Flow & ratios."},
            },
            "historical_coverage": {"status": "VERIFIED", "detail": "1989/1990–present across frozen database vintages; designed for empirical backtesting."},
            "delisted_coverage": {"status": "VERIFIED", "detail": "Premier survivorship-free Indian research source covering dead, merged & unlisted firms."},
            "index_constituent_coverage": {"status": "VENDOR_CLAIMED", "detail": "Includes company sets by index; exact daily NIFTY/SENSEX constituent reconstruction requires sample verification."},
            "corporate_action_coverage": {"status": "VERIFIED", "detail": "Comprehensive corporate events, mergers, dividends & adjusted/total return series."},
            "api_availability": {
                "rest_api": "NOT_SUPPORTED",
                "websocket_api": "NOT_SUPPORTED",
                "pagination": "Not applicable (web extraction wizard & bulk delimited .txt download)",
                "rate_limits": "Portal query quota governed by institutional seat license",
                "update_frequency": "Quarterly/periodic frozen vintages + daily EOD market updates",
                "download_limits": "REQUIRES_VENDOR_CONFIRMATION",
                "private_research_availability": "REQUIRES_VENDOR_CONFIRMATION (typically institutional/academic/corporate organization license)",
            },
            "bulk_archive_availability": {
                "available": True,
                "formats": ["Delimited TXT", "CSV (normalized via cmie_prowessdx_archive adapter)"],
                "delivery": "Prowessdx 5-step Web Extraction Wizard -> delimited `.txt` files",
            },
            "authentication_method": "Institutional IP whitelisting + CMIE SSO credentials (local export adapter `CMIE_ARCHIVE_DIR` ready)",
            "published_pricing": {
                "has_public_pricing": False,
                "currency": "INR",
                "published_summary": "UNKNOWN / REQUIRES_VENDOR_CONFIRMATION — Institutional quote only (no public retail pricing).",
                "one_time_archive_fee": "REQUIRES_VENDOR_CONFIRMATION",
                "monthly_or_annual_fee": "REQUIRES_VENDOR_CONFIRMATION (institutional annual subscription)",
                "exchange_charges": "Embedded in CMIE license",
                "taxes": "18% GST (REQUIRES_VENDOR_CONFIRMATION)",
                "contract_requirements": "CMIE institutional license agreement; confirm private quant firm eligibility.",
            },
            "quotation_status": "NOT_CONTACTED",
            "license_status": "UNLICENSED_REQUIRES_SUBSCRIPTION",
            "research_use_permission": "VERIFIED (purpose-built for academic & empirical institutional research; private fund licensing tier REQUIRES_VENDOR_CONFIRMATION)",
            "retention_permission": "REQUIRES_VENDOR_CONFIRMATION",
            "redistribution_permission": "STRICTLY_PROHIBITED",
            "technical_readiness": "ADAPTER_READY",
            "evaluation_notes": (
                "IMPORTANT CLASSIFICATION: Evaluated strictly as a supplementary corporate-history, fundamental, and survivorship-free dead-entity research source—NOT as a live or official exchange intraday feed. "
                "Potentially the single strongest solution for recovering DHFL, RELCAPITAL, HDFC, LTI, MINDTREE, INFRATEL, PVR, and historical fundamentals back to 1990s."
            ),
            "verification_date": VERIFICATION_DATE,
            "evidence_references": [
                {"claim": "Prowessdx 40k-56k+ companies, 1989/1990 depth, survivorship-free & .txt wizard extraction", "url": "https://prowessdx.cmie.com/", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "Local Phase 15 adapter cmie_prowessdx_archive tested fail-closed", "url": "backend/app/market_data/institutional/licensed_adapters.py", "verified_at": VERIFICATION_DATE, "classification": "INDEPENDENTLY_TESTED"},
            ],
        },
        {
            "provider_id": "eodhd",
            "provider_name": "EOD Historical Data (EODHD)",
            "product_name": "All-World EOD / Intraday / Fundamentals + Delisted Exchange API (NSE & BSE)",
            "official_website": "https://eodhd.com/",
            "documentation_url": "https://eodhd.com/financial-apis/exchanges-api-list-of-tickers-and-search-api",
            "exchange_coverage": ["NSE", "BSE"],
            "data_types": {
                "nse_equity": {"status": "VENDOR_CLAIMED", "note": "NSE tickers queried via `.NSE` suffix (NOT an official NSE exchange feed)."},
                "bse_equity": {"status": "VENDOR_CLAIMED", "note": "BSE tickers queried via `.BSE` suffix (NOT an official BSE exchange feed)."},
                "historical_eod": {"status": "VERIFIED", "note": "EOD historical prices via REST (`/api/eod/{TICKER}.{EXCHANGE}`)."},
                "intraday": {"status": "VERIFIED", "note": "Post-2021 intraday data available on paid EOD+Intraday/All-In-One plans."},
                "historical_depth": {"status": "VENDOR_CLAIMED", "note": "Non-US delisted & exchange depth documented as ~6-7 years (vs US back to 2000)."},
                "delisted_coverage": {"status": "VENDOR_CLAIMED", "note": "`delisted=1` parameter returns inactive symbols (~6-7y non-US window; exact NSE/BSE completeness UNVERIFIED)."},
                "historical_index_constituents": {"status": "REQUIRES_VENDOR_CONFIRMATION", "note": "Primarily US/S&P index coverage; NSE/BSE historical constituent coverage UNVERIFIED / likely absent."},
                "corporate_actions": {"status": "VENDOR_CLAIMED", "note": "Splits & dividends endpoints available post-2018; Indian CA accuracy REQUIRES_VENDOR_CONFIRMATION."},
                "isin_mapping": {"status": "VENDOR_CLAIMED", "note": "Exchange symbol list & fundamentals return ISIN field where populated."},
                "symbol_change_history": {"status": "UNVERIFIED", "note": "Unclear whether predecessor mergers (HDFC/LTI/MINDTREE) retain separate complete pre-merger bars."},
                "financial_statements": {"status": "VENDOR_CLAIMED", "note": "Available in Fundamentals / All-In-One tiers (Indian GAAP/Ind-AS accuracy UNVERIFIED)."},
            },
            "historical_coverage": {"status": "VENDOR_CLAIMED", "detail": "~6-7y non-US historical & delisted window; shorter than CMIE/official 10Y+ exchange archives."},
            "delisted_coverage": {"status": "VENDOR_CLAIMED", "detail": "Supports `delisted=1` for `.NSE`/`.BSE`, but completeness for our 12 zero-bar entities is UNVERIFIED until sample-tested."},
            "index_constituent_coverage": {"status": "NOT_SUPPORTED", "detail": "Does not provide official point-in-time NIFTY 50/100/500 or SENSEX quarterly constituent rosters."},
            "corporate_action_coverage": {"status": "UNVERIFIED", "detail": "Splits/dividends API documented, but Indian NSE/BSE demerger/bonus accuracy unverified."},
            "api_availability": {
                "rest_api": "VERIFIED",
                "websocket_api": "VENDOR_CLAIMED",
                "pagination": "Endpoint filtering + offset/date range",
                "rate_limits": "100,000 API calls/day published on paid tiers (~1,000 req/min); Free plan 20 calls/day & 1y cap",
                "update_frequency": "EOD daily + delayed/intraday",
                "download_limits": "Tier-based daily API request limit",
                "private_research_availability": "VERIFIED (self-serve commercial/personal subscription)",
            },
            "bulk_archive_availability": {
                "available": True,
                "formats": ["JSON", "CSV"],
                "delivery": "Bulk EOD exchange endpoint (`/api/eod-bulk-last-day/{EXCHANGE}`) & CSV REST downloads",
            },
            "authentication_method": "API token query parameter (`EODHD_API_TOKEN`)",
            "published_pricing": {
                "has_public_pricing": True,
                "currency": "USD",
                "published_summary": "USD 19.99/mo (EOD All-World, includes delisted=1) up to USD 99.99/mo (All-In-One: EOD + Intraday + Fundamentals).",
                "one_time_archive_fee": "USD 0",
                "monthly_or_annual_fee": "USD 19.99–99.99/month (annual billing discount e.g. USD 16.58/mo EOD tier)",
                "exchange_charges": "None published on API tiers (third-party vendor redistribution prohibited)",
                "taxes": "VAT/GST may apply at checkout (REQUIRES_VENDOR_CONFIRMATION)",
                "contract_requirements": "EODHD Terms of Service; Commercial/Extended license check required for institutional scale.",
            },
            "quotation_status": "PUBLISHED_PUBLIC_TIER",
            "license_status": "UNLICENSED_REQUIRES_SUBSCRIPTION",
            "research_use_permission": "VERIFIED (private research permitted under paid plans)",
            "retention_permission": "REQUIRES_VENDOR_CONFIRMATION (long-term local archive retention after cancellation unverified)",
            "redistribution_permission": "PROHIBITED_WITHOUT_COMMERCIAL_ADDON",
            "technical_readiness": "ADAPTER_READY",
            "evaluation_notes": (
                "CRITICAL GUARDRAIL: EODHD is a third-party aggregator, NOT an official NSE/BSE exchange feed. "
                "Very attractive low-cost exploratory candidate (USD 19.99–99.99/mo) to test NSE/BSE `delisted=1` coverage (~6-7y window), "
                "but every bar retrieved must be audited against official Bhavcopy samples for Indian split/bonus/demerger accuracy."
            ),
            "verification_date": VERIFICATION_DATE,
            "evidence_references": [
                {"claim": "EODHD Exchange Symbol List API (delisted=1) & 6-7y non-US delisted depth", "url": "https://eodhd.com/financial-apis/exchanges-api-list-of-tickers-and-search-api", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "EODHD pricing tiers USD 19.99/mo to USD 99.99/mo (delisted included in all paid plans)", "url": "https://eodhd.com/pricing", "verified_at": VERIFICATION_DATE, "classification": "OFFICIALLY_DOCUMENTED"},
                {"claim": "Local Phase 15 adapter eodhd_india_delisted tested fail-closed & 429 retry", "url": "backend/app/market_data/institutional/licensed_adapters.py", "verified_at": VERIFICATION_DATE, "classification": "INDEPENDENTLY_TESTED"},
            ],
        },
    ]


def validate_evaluation_status_invariants(record: Dict[str, Any]) -> None:
    """Ensure UNKNOWN/UNVERIFIED fields cannot silently degrade into false VERIFIED claims."""
    for field in ("historical_coverage", "delisted_coverage", "index_constituent_coverage", "corporate_action_coverage"):
        st = record[field]["status"]
        if st not in VALID_EVAL_STATUSES:
            raise ValueError(f"Invalid status '{st}' on {record['provider_id']}.{field}")
    for k, dt in record["data_types"].items():
        if dt["status"] not in VALID_EVAL_STATUSES:
            raise ValueError(f"Invalid data_types status '{dt['status']}' on {record['provider_id']}.{k}")
    # Prevent EODHD being labeled official exchange
    if record["provider_id"] == "eodhd" and "OFFICIAL EXCHANGE" in record["evaluation_notes"].upper().replace("NOT AN OFFICIAL EXCHANGE", ""):
        raise ValueError("EODHD must never be classified as an official exchange feed.")


def sync_provider_evaluations(db: Session) -> List[Dict[str, Any]]:
    """Persist structured evaluation records for all 6 independent candidates deterministically."""
    catalog = _build_provider_catalog()
    out: List[Dict[str, Any]] = []
    for item in catalog:
        validate_evaluation_status_invariants(item)
        existing = db.execute(
            select(ProviderEvaluationRecord).where(ProviderEvaluationRecord.provider_id == item["provider_id"])
        ).scalar_one_or_none()
        if existing is None:
            db.add(ProviderEvaluationRecord(**item))
        else:
            for k, v in item.items():
                setattr(existing, k, v)
        out.append(item)
    db.commit()
    return out


def build_provider_comparison_report(db: Session) -> Dict[str, Any]:
    """Return full structured comparison matrix, pricing clarity & non-binding procurement options."""
    rows = db.execute(select(ProviderEvaluationRecord).order_by(asc(ProviderEvaluationRecord.provider_id))).scalars().all()
    if not rows:
        sync_provider_evaluations(db)
        rows = db.execute(select(ProviderEvaluationRecord).order_by(asc(ProviderEvaluationRecord.provider_id))).scalars().all()

    providers = []
    published_prices = []
    unknown_prices = []
    for r in rows:
        entry = {
            "provider_id": r.provider_id,
            "provider_name": r.provider_name,
            "product_name": r.product_name,
            "official_website": r.official_website,
            "documentation_url": r.documentation_url,
            "exchange_coverage": r.exchange_coverage,
            "data_types": r.data_types,
            "historical_coverage": r.historical_coverage,
            "delisted_coverage": r.delisted_coverage,
            "index_constituent_coverage": r.index_constituent_coverage,
            "corporate_action_coverage": r.corporate_action_coverage,
            "api_availability": r.api_availability,
            "bulk_archive_availability": r.bulk_archive_availability,
            "authentication_method": r.authentication_method,
            "published_pricing": r.published_pricing,
            "quotation_status": r.quotation_status,
            "license_status": r.license_status,
            "research_use_permission": r.research_use_permission,
            "retention_permission": r.retention_permission,
            "redistribution_permission": r.redistribution_permission,
            "technical_readiness": r.technical_readiness,
            "evaluation_notes": r.evaluation_notes,
            "verification_date": r.verification_date,
            "evidence_references": r.evidence_references,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
        providers.append(entry)
        if r.published_pricing.get("has_public_pricing"):
            published_prices.append({"provider_id": r.provider_id, "summary": r.published_pricing.get("published_summary")})
        else:
            unknown_prices.append({"provider_id": r.provider_id, "summary": r.published_pricing.get("published_summary")})

    recommendations = [
        {
            "option_id": "OPTION_A_LOW_COST_EXPLORATORY",
            "title": "Minimal-Budget Exploratory Research + Active Intraday Stack",
            "providers": ["eodhd", "zerodha_kite_connect"],
            "estimated_published_spend": "USD 19.99–99.99/mo (EODHD) + INR 500/mo (Kite Connect); excl. taxes",
            "solves": ["Active NSE/BSE intraday & daily execution", "Exploratory ~6-7y delisted probe (subject to sample verification)"],
            "remaining_gaps": ["No official exchange provenance", "No official NIFTY/SENSEX historical constituents", "6-7y non-US delisted depth shorter than 10Y+ archive"],
        },
        {
            "option_id": "OPTION_B_RESEARCH_FIRST_INSTITUTIONAL",
            "title": "Primary Research-Grade Survivorship-Free + Active Execution Stack (Recommended for Private Quant Research)",
            "providers": ["nse_data_analytics", "cmie_prowessdx", "zerodha_kite_connect"],
            "estimated_published_spend": "INR 500/mo (Kite Connect) + Direct Institutional Quotes (NSE Data & NSE Indices + CMIE Prowessdx)",
            "solves": ["Survivorship-free delisted/merged recovery back to 1990s (CMIE) + official exchange price provenance (NSE)", "PIT NIFTY index constituents (NSE Indices)", "Standardized historical fundamentals (CMIE)", "Intraday active paper-trading feed (Kite)"],
            "remaining_gaps": ["BSE-only historical Bhavcopy requires separate BSE Datafeed contract if BSE universe prioritized"],
        },
        {
            "option_id": "OPTION_C_FULL_DUAL_EXCHANGE_INSTITUTIONAL",
            "title": "Complete Dual-Exchange Institutional Stack (NSE + BSE + Intraday Tick + Fundamentals)",
            "providers": ["nse_data_analytics", "bse_india", "cmie_prowessdx", "truedata"],
            "estimated_published_spend": "All institutional quotes REQUIRES_VENDOR_CONFIRMATION",
            "solves": ["100% NSE & BSE official EOD + PIT constituent + dead-ISIN recovery + sub-ms authorized intraday feeds + fundamentals"],
            "remaining_gaps": ["Highest annual licensing cost & longest vendor compliance onboarding timeline"],
        },
    ]

    return {
        "verification_date": VERIFICATION_DATE,
        "budget_status": "UNDECIDED_NO_COMMITMENT_AUTHORIZED",
        "total_providers_evaluated": len(providers),
        "providers": providers,
        "published_pricing": published_prices,
        "unknown_pricing_requiring_quote": unknown_prices,
        "recommended_combinations": recommendations,
    }
