import sqlite3
from datetime import datetime

def init_db():
    conn = sqlite3.connect('trading_stats.db')
    cursor = conn.cursor()
    # Створюємо таблицю з усіма необхідними полями для аналізу
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS trades (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT,
            side TEXT,
            entry_price REAL,
            exit_price REAL,
            pnl REAL,
            max_pnl REAL,        -- Максимальний плюс під час угоди
            min_pnl REAL,        -- Максимальна просадка під час угоди
            exit_reason TEXT,    -- Причина виходу (TP, SL, Emergency)
            rel_vol REAL,        -- Відносний об'єм на вході
            hour INTEGER,        -- Година входу
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def log_trade(symbol, side, entry, exit, pnl, max_pnl, min_pnl, exit_reason, rel_vol=0):
    """Універсальна функція для запису результатів угоди"""
    conn = sqlite3.connect('trading_stats.db')
    cursor = conn.cursor()
    now = datetime.now()
    
    cursor.execute('''
        INSERT INTO trades (
            symbol, side, entry_price, exit_price, pnl, 
            max_pnl, min_pnl, exit_reason, rel_vol, hour, timestamp
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ''', (
        symbol, side, entry, exit, pnl, 
        max_pnl, min_pnl, exit_reason, rel_vol, now.hour, now
    ))
    
    conn.commit()
    conn.close()

def get_daily_pnl():
    conn = sqlite3.connect('trading_stats.db')
    cursor = conn.cursor()
    # Рахуємо PnL за поточну добу
    cursor.execute("SELECT SUM(pnl) FROM trades WHERE date(timestamp) = date('now')")
    res = cursor.fetchone()[0]
    conn.close()
    return res or 0

def get_stats_by_coin():
    conn = sqlite3.connect('trading_stats.db')
    cursor = conn.cursor()
    # Статистика: монета, сумарний PnL, кількість угод
    cursor.execute("SELECT symbol, SUM(pnl), COUNT(*) FROM trades GROUP BY symbol ORDER BY SUM(pnl) DESC")
    res = cursor.fetchall()
    conn.close()
    return res

def get_stats_by_hour():
    conn = sqlite3.connect('trading_stats.db')
    cursor = conn.cursor()
    # Аналіз по годинах для пошуку "прибуткових вікон"
    cursor.execute("SELECT hour, SUM(pnl), COUNT(*) FROM trades GROUP BY hour ORDER BY hour")
    res = cursor.fetchall()
    conn.close()
    return res

def clear_db():
    try:
        conn = sqlite3.connect('trading_stats.db')
        cursor = conn.cursor()
        cursor.execute('DELETE FROM trades')
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Помилка очищення БД: {e}")
        return False