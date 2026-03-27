import pandas as pd
import numpy as np
from datetime import datetime

# --- НАЛАШТУВАННЯ ---
BASE_VOLUME_MULTIPLIER = 1.8
BREAKOUT_PERIOD = 5
MIN_BODY_RATIO = 0.4

# Твоя нова стратегія (цілі в USDT)
TP_USD = 2.0  # Профіт 2 бакса
SL_USD = 1.0  # Лосс 1 бакс

# "Чорний список" годин (UTC) для тесту (поки порожній, як ти просив)
BAD_HOURS = []

def is_time_to_trade():
    """Перевірка, чи зараз сприятливий час для входу"""
    current_hour = datetime.utcnow().hour
    return current_hour not in BAD_HOURS

def calculate_qty(symbol_price, target_usd=5, leverage=20):
    """Розрахунок кількості монет для входу на 5$ з 20 плечем"""
    if symbol_price <= 0: return 0
    trade_value = target_usd * leverage
    qty = trade_value / symbol_price
    
    # Округлення для Bybit залежно від ціни активу
    if symbol_price > 1000: return round(qty, 3)
    if symbol_price > 10: return round(qty, 2)
    return round(qty, 1)

def get_adaptive_threshold(df):
    """Підвищує поріг об'єму, якщо волатильність низька"""
    recent_atr = (df['high'].iloc[-10:] - df['low'].iloc[-10:]).mean()
    prev_atr = (df['high'].iloc[-20:-10] - df['low'].iloc[-20:-10]).mean()
    
    if recent_atr < prev_atr * 0.8: 
        return BASE_VOLUME_MULTIPLIER * 1.25 
    return BASE_VOLUME_MULTIPLIER

def check_signals(df):
    """Пошук сигналу на вхід"""
    # 1. Перевірка години
    if not is_time_to_trade():
        return "WAIT", 0

    if len(df) < 21: return "WAIT", 0
    
    # 2. Адаптивний поріг об'єму
    dynamic_multiplier = get_adaptive_threshold(df)
    avg_vol = df['volume'].iloc[-21:-1].mean()
    curr_vol = df['volume'].iloc[-1]
    rel_vol = round(curr_vol / avg_vol, 2) if avg_vol > 0 else 0
    
    # 3. Перевірка якості свічки (тіло > 40%)
    candle_range = df['high'].iloc[-1] - df['low'].iloc[-1]
    body_size = abs(df['close'].iloc[-1] - df['open'].iloc[-1])
    is_good_quality = (body_size / candle_range) > MIN_BODY_RATIO if candle_range > 0 else False

    # 4. Умови пробою максимуму/мінімуму за 5 свічок
    prev_max = df['high'].iloc[-BREAKOUT_PERIOD-1:-1].max()
    prev_min = df['low'].iloc[-BREAKOUT_PERIOD-1:-1].min()
    curr_close = df['close'].iloc[-1]
    
    # Сигнал Long
    if rel_vol > dynamic_multiplier and curr_close > prev_max and is_good_quality:
        return "BUY", rel_vol
    
    # Сигнал Short
    if rel_vol > dynamic_multiplier and curr_close < prev_min and is_good_quality:
        return "SELL", rel_vol
        
    return "WAIT", 0

def get_stop_loss_price(price, side, qty):
    """Розрахунок ціни стоп-лоссу для втрати рівно $1.0"""
    if qty <= 0: return None
    price_diff = SL_USD / qty
    
    if side == "Buy":
        sl_price = price - price_diff
    else:
        sl_price = price + price_diff
    return round(sl_price, 4)

def get_take_profit_price(price, side, qty):
    """Розрахунок ціни тейк-профіту для прибутку рівно $2.0"""
    if qty <= 0: return None
    price_diff = TP_USD / qty
    
    if side == "Buy":
        tp_price = price + price_diff
    else:
        tp_price = price - price_diff
    return round(tp_price, 4)

def check_exit_signals(df, entry_side, entry_rel_vol):
    """Emergency Exit: Зустрічний аномальний об'єм"""
    curr_vol = df['volume'].iloc[-1]
    avg_vol = df['volume'].iloc[-21:-1].mean()
    curr_rel_vol = curr_vol / avg_vol if avg_vol > 0 else 0
    
    curr_close = df['close'].iloc[-1]
    curr_open = df['open'].iloc[-1]
    
    if entry_side == "Buy" and curr_close < curr_open and curr_rel_vol > entry_rel_vol:
        return True
        
    if entry_side == "Sell" and curr_close > curr_open and curr_rel_vol > entry_rel_vol:
        return True
        
    return False