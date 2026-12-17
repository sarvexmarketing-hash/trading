export interface IndexQuote {
  symbol: string;
  name: string;
  exchange: string;
  last_price: number;
  change: number;
  change_pct: number;
  data_freshness: string;
  timestamp: string;
}

export interface StockItem {
  id: number;
  symbol: string;
  name: string;
  exchange: string;
  instrument_type: string;
  sector: string;
  industry: string;
  index_membership: string | null;
  market_cap_cr: number | null;
  last_price: number;
  change: number;
  change_pct: number;
  volume: number;
  data_freshness: string;
  market_status: string;
}

export interface CandlePoint {
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
  vwap: number | null;
  sma_20: number | null;
  sma_50: number | null;
  ema_20: number | null;
  bb_upper: number | null;
  bb_lower: number | null;
}

export interface TradingSignalItem {
  signal_id?: string;
  symbol: string;
  name?: string;
  sector?: string;
  classification: string;
  horizon: string;
  reference_price: number;
  predicted_direction: string;
  expected_return_range_pct: [number, number];
  prob_positive_return: number;
  entry_zone: [number, number];
  stop_loss: number;
  target_1: number;
  target_2: number;
  risk_reward_ratio: number;
  volatility_level: string;
  model_agreement: number;
  prediction_timestamp: string;
  data_freshness: string;
  risk_approved: boolean;
  risk_rejection_reason: string | null;
  explanation: string;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: string;
}
