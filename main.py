import os
import time
from datetime import datetime
import telebot
import pandas as pd
from pybit.unified_trading import HTTP
from threading import Thread
import strategy
import database

# --- CONFIG ---
API_KEY = os.getenv("API_KEY")
API_SECRET = os.getenv("API_SECRET")
TG_TOKEN = os.getenv("TELEGRAM_TOKEN")
TG_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

COST_PER_TRADE = 5.0
LEVERAGE = 20
SYMBOLS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "ADAUSDT", 
           "DOTUSDT", "MATICUSDT", "LTCUSDT", "AVAXUSDT", "LINKUSDT",
           "NEARUSDT", "STXUSDT", "FETUSDT", "INJUSDT", "RNDRUSDT"]

bot = telebot.TeleBot(TG_TOKEN)
session = HTTP(testnet=False, demo=True, api_key=API_KEY, api_secret=API_SECRET)
database.init_db()

# Оперативна пам'ять бота для відстеження ходу угоди
active_tracking = {}

def get_main_keyboard():
    markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.add("💰 Баланс", "📊 Поточні угоди")
    markup.add("📈 Статистика монет", "📅 Денний звіт")
    markup.add("🕒 Статистика по часам", "⚠️ PANIC SELL")
    markup.add("🧹 Очистити статистику", "📤 Експорт бази")
    return markup

@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.send_message(TG_CHAT_ID, "🚀 Снайпер об'ємів активований (Система 2:1 + Tracking).", reply_markup=get_main_keyboard())

@bot.message_handler(func=lambda message: True)
def handle_messages(message):
    if message.text == "💰 Баланс":
        try:
            res = session.get_wallet_balance(accountType="UNIFIED", coin="USDT")
            data = res['result']['list'][0]['coin'][0]
            bot.send_message(TG_CHAT_ID, f"💵 *Wallet:* `{data['walletBalance']}`\n📉 *Equity:* `{data['equity']}`", parse_mode="Markdown")
        except: bot.send_message(TG_CHAT_ID, "❌ Помилка балансу")
    
    elif message.text == "📊 Поточні угоди":
        try:
            res = session.get_positions(category="linear", settleCoin="USDT")
            active = [p for p in res['result']['list'] if float(p['size'] or 0) > 0]
            if not active: 
                bot.send_message(TG_CHAT_ID, "📭 Активних угод немає."); return
            
            for p in active:
                symbol = p['symbol']
                pnl = p['unrealisedPnl']
                track = active_tracking.get(symbol, {})
                max_p = track.get('max_pnl', 0)
                min_p = track.get('min_pnl', 0)
                
                msg = (
                    f"🔹 *{symbol}* ({p['side']})\n"
                    f"💰 PnL: `{pnl} USDT`\n"
                    f"🚀 Макс: `+{max_p:.2f}` | 📉 Мін: `{min_p:.2f}`\n"
                    f"📊 Vol: `x{track.get('rel_vol', 0)}`"
                )
                bot.send_message(TG_CHAT_ID, msg, parse_mode="Markdown")
        except: bot.send_message(TG_CHAT_ID, "❌ Помилка отримання позицій")

    elif message.text == "📈 Статистика монет":
        stats = database.get_stats_by_coin()
        if not stats: bot.send_message(TG_CHAT_ID, "📊 Порожньо"); return
        msg = "📈 *Прибуток по монетах:*\n" + "\n".join([f"• {r[0]}: {r[1]:.2f} USDT ({r[2]} угод)" for r in stats])
        bot.send_message(TG_CHAT_ID, msg, parse_mode="Markdown")

    elif message.text == "🕒 Статистика по часам":
        h_stats = database.get_stats_by_hour()
        if not h_stats: bot.send_message(TG_CHAT_ID, "🕒 Порожньо"); return
        msg = "🕒 *Прибуток по годинах (UTC):*\n" + "\n".join([f"{'🟢' if r[1]>0 else '🔴'} {r[0]}:00 — {r[1]:.2f} USDT" for r in h_stats])
        bot.send_message(TG_CHAT_ID, msg, parse_mode="Markdown")

    elif message.text == "📅 Денний звіт":
        pnl = database.get_daily_pnl()
        bot.send_message(TG_CHAT_ID, f"📅 *PnL за сьогодні:* `{pnl:.2f} USDT`", parse_mode="Markdown")

    elif message.text == "🧹 Очистити статистику":
        if database.clear_db(): bot.send_message(TG_CHAT_ID, "🧹 База очищена.")
        
    elif message.text == "📤 Експорт бази":
        try:
            with open('trading_stats.db', 'rb') as f:
                bot.send_document(TG_CHAT_ID, f, caption="📂 Файл бази даних для аналізу.")
        except: bot.send_message(TG_CHAT_ID, "❌ Помилка при експорті.")

    elif message.text == "⚠️ PANIC SELL":
        try:
            res = session.get_positions(category="linear", settleCoin="USDT")
            for p in res['result']['list']:
                if float(p['size'] or 0) > 0:
                    side = "Sell" if p['side'] == "Buy" else "Buy"
                    session.place_order(category="linear", symbol=p['symbol'], side=side, orderType="Market", qty=p['size'])
            bot.send_message(TG_CHAT_ID, "🛑 ВСЕ ЗАКРИТО")
        except: bot.send_message(TG_CHAT_ID, "❌ Помилка Panic Sell")

def trading_loop():
    global active_tracking
    while True:
        try:
            pos_res = session.get_positions(category="linear", settleCoin="USDT")['result']['list']
            current_active = {p['symbol']: p for p in pos_res if float(p['size'] or 0) > 0}

            # 1. ОБРОБКА ЗАКРИТТЯ ТА ЛОГУВАННЯ
            for symbol in list(active_tracking.keys()):
                if symbol not in current_active:
                    time.sleep(3) 
                    try:
                        closed = session.get_closed_pnl(category="linear", symbol=symbol, limit=1)['result']['list']
                        if closed:
                            c = closed[0]
                            data = active_tracking[symbol]
                            pnl_val = float(c['closedPnl'])
                            
                            # Визначаємо причину для БД
                            reason = "TP 2$" if pnl_val >= 1.7 else ("SL 1$" if pnl_val <= -0.8 else "Exit Signal/Manual")

                            database.log_trade(
                                symbol=symbol, side=c['side'], 
                                entry=float(c['avgEntryPrice']), exit=float(c['avgExitPrice']), 
                                pnl=pnl_val, max_pnl=data.get('max_pnl', 0), 
                                min_pnl=data.get('min_pnl', 0), exit_reason=reason, 
                                rel_vol=data.get('rel_vol', 0)
                            )
                            bot.send_message(TG_CHAT_ID, f"🏁 *ЗАКРИТО {symbol}* | PnL: `{pnl_val:.2f}`\n🚀 Max: `{data.get('max_pnl', 0):.2f}` | 📉 Min: `{data.get('min_pnl', 0):.2f}`", parse_mode="Markdown")
                    except: pass
                    del active_tracking[symbol]

            # 2. МОНІТОРИНГ ТА ВХІД
            for symbol in SYMBOLS:
                try:
                    kline = session.get_kline(category="linear", symbol=symbol, interval="15", limit=50)
                    df = pd.DataFrame(kline['result']['list'], columns=['time','open','high','low','close','volume','turnover'])
                    df[['close','high','low','open','volume']] = df[['close','high','low','open','volume']].astype(float)
                    df = df.iloc[::-1].reset_index(drop=True)

                    # --- МОНІТОРИНГ ВІДКРИТОЇ ПОЗИЦІЇ ---
                    if symbol in current_active:
                        pos = current_active[symbol]
                        curr_pnl = float(pos['unrealisedPnl'])
                        
                        if symbol not in active_tracking:
                            active_tracking[symbol] = {'max_pnl': curr_pnl, 'min_pnl': curr_pnl, 'rel_vol': 0}
                        
                        # Оновлюємо рекорди поки ми в угоді
                        active_tracking[symbol]['max_pnl'] = max(active_tracking[symbol].get('max_pnl', 0), curr_pnl)
                        active_tracking[symbol]['min_pnl'] = min(active_tracking[symbol].get('min_pnl', 0), curr_pnl)

                        # Перевірка на Emergency Exit (зустрічний імпульс)
                        if strategy.check_exit_signals(df, pos['side'], active_tracking[symbol].get('rel_vol', 0)):
                            side_to_close = "Sell" if pos['side'] == "Buy" else "Buy"
                            session.place_order(category="linear", symbol=symbol, side=side_to_close, orderType="Market", qty=pos['size'])
                            bot.send_message(TG_CHAT_ID, f"⚠️ *EMERGENCY EXIT {symbol}*")
                        
                        continue

                    # --- ПОШУК НОВИХ СИГНАЛІВ ---
                    signal, rel_vol = strategy.check_signals(df)
                    if signal != "WAIT":
                        side = "Buy" if signal == "BUY" else "Sell"
                        price = float(session.get_tickers(category="linear", symbol=symbol)['result']['list'][0]['lastPrice'])
                        qty = strategy.calculate_qty(price, COST_PER_TRADE, LEVERAGE)
                        
                        # Розрахунок цін TP/SL на основі $2/$1
                        sl = strategy.get_stop_loss_price(price, side, qty)
                        tp = strategy.get_take_profit_price(price, side, qty)
                        
                        session.place_order(
                            category="linear", symbol=symbol, side=side, orderType="Market", 
                            qty=str(qty), stopLoss=str(sl), takeProfit=str(tp),
                            tpTriggerBy="MarkPrice", slTriggerBy="MarkPrice"
                        )
                        active_tracking[symbol] = {'max_pnl': 0, 'min_pnl': 0, 'rel_vol': rel_vol}
                        bot.send_message(TG_CHAT_ID, f"🚀 *ВХІД {symbol}* (Vol x{rel_vol})\n🎯 TP: `{tp}` | 🛡 SL: `{sl}`", parse_mode="Markdown")
                    
                    time.sleep(0.1)
                except Exception as e:
                    print(f"Помилка по {symbol}: {e}")

        except Exception as e: 
            print(f"Критична помилка в циклі: {e}")
        
        time.sleep(30)

if __name__ == "__main__":
    try:
        bot.remove_webhook()
        Thread(target=trading_loop, daemon=True).start()
        bot.polling(none_stop=True)
    except Exception as e:
        print(f"Критична помилка при запуску: {e}")
        time.sleep(10)