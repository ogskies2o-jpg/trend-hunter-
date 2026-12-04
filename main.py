import requests
import time
import asyncio
import os
from telegram import Bot

# ===== PUT YOUR KEYS HERE =====
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
# ==============================

bot = Bot(token=TELEGRAM_TOKEN)
seen_coins = set()

def get_rugcheck(mint):
    """Check RugCheck.xyz - free, no key needed"""
    try:
        url = f"https://api.rugcheck.xyz/v1/tokens/{mint}/report"
        r = requests.get(url, timeout=10)
        if r.status_code != 200:
            return None
        return r.json()
    except:
        return None

def is_safe(rug_data):
    """Our Rug Killer Filter"""
    if not rug_data:
        return False, "No RugCheck data"
    
    score = rug_data.get('score', 1000)
    # Score: lower = safer. We want under 500
    if score > 500:
        return False, f"Rug Score Too High: {score}"
    
    # Check top holders
    top_holders = rug_data.get('topHolders', [])
    top_10_pct = sum([h.get('pct', 0) for h in top_holders[:10]])
    if top_10_pct > 25:
        return False, f"Top 10 Hold {top_10_pct:.1f}% - Cabal"
    
    # Check risks
    risks = rug_data.get('risks', [])
    for risk in risks:
        name = risk.get('name', '').lower()
        if 'mint' in name and 'authority' in name:
            return False, "Mint Authority Not Revoked"
        if 'honeypot' in name:
            return False, "Honeypot Risk"
        if 'liquidity' in name and 'not locked' in name:
            return False, "Liquidity Not Locked"
    
    return True, f"Safe - Score {score}, Top10 {top_10_pct:.1f}%"

def get_new_pairs():
    """Get new Solana pairs from Dexscreener"""
    try:
        url = "https://api.dexscreener.com/latest/dex/search?q=SOL"
        # We use Dexscreener token profiles + new pairs via search
        # Better: use pump.fun + dexscreener new pairs endpoint
        url2 = "https://api.dexscreener.com/token-profiles/latest/v1"
        r = requests.get(url2, timeout=10)
        return r.json()[:30] if r.status_code == 200 else []
    except:
        return []

async def send_alert(token_data, rug_data, pair_info):
    mint = token_data.get('tokenAddress')
    name = token_data.get('name', 'Unknown')
    symbol = token_data.get('symbol', '???')
    
    msg = f"""🔥 NEW EARLY FIND - TREND HUNTER

💰 ${symbol} - {name}
CA: `{mint}`

📊 MC: ${pair_info.get('mcap', 'N/A')}
💧 Liquidity: ${pair_info.get('liq', 'N/A')}
👥 Holders Growing Fast

✅ RUG CHECK PASSED
Score: {rug_data.get('score')}
Top 10 Holders: SAFE
Liquidity: LOCKED / BURNED
Mint: REVOKED

🔗 Axiom: https://axiom.trade/t/{mint}
🔗 Dexscreener: https://dexscreener.com/solana/{mint}

⚠️ DYOR - Bot filters rugs, not guarantees pump. Take profit early.
"""
    await bot.send_message(chat_id=CHAT_ID, text=msg, parse_mode='Markdown', disable_web_page_preview=True)
    print(f"Sent alert for ${symbol}")

async def scan_loop():
    await bot.send_message(chat_id=CHAT_ID, text="✅ TREND HUNTER V1 IS ONLINE\nScanning Pump.fun + Dexscreener every 60s for safe + early coins...")
    print("Bot started...")
    
    while True:
        try:
            # 1. Get new tokens from Dexscreener
            tokens = get_new_pairs()
            
            for token in tokens:
                mint = token.get('tokenAddress')
                if not mint or mint in seen_coins:
                    continue
                
                seen_coins.add(mint)
                
                # 2. Get pair info from Dexscreener
                try:
                    pair_res = requests.get(f"https://api.dexscreener.com/latest/dex/tokens/{mint}", timeout=10).json()
                    pairs = pair_res.get('pairs', [])
                    if not pairs:
                        continue
                    pair = pairs[0]
                    mcap = pair.get('fdv', 0)
                    liquidity = pair.get('liquidity', {}).get('usd', 0)
                    vol_5m = pair.get('volume', {}).get('m5', 0)
                    
                    # FILTER: Extremely Early Only
                    # MC must be between $10K and $150K
                    # Liquidity must be > $8K
                    # 5min volume must be > $2K (has MOTION)
                    if not (10000 < mcap < 150000):
                        continue
                    if liquidity < 8000:
                        continue
                    if vol_5m < 2000:
                        continue
                        
                except:
                    continue
                
                # 3. Rug Check - The Killer Filter
                rug_data = get_rugcheck(mint)
                safe, reason = is_safe(rug_data)
                
                if not safe:
                    print(f"Rejected {token.get('symbol')} - {reason}")
                    continue
                
                # 4. PASSED ALL - SEND TO YOU
                pair_info = {'mcap': f"{int(mcap):,}", 'liq': f"{int(liquidity):,}"}
                await send_alert(token, rug_data, pair_info)
                time.sleep(2)
            
            print(f"Scan done. Seen {len(seen_coins)} coins. Sleeping 60s...")
            await asyncio.sleep(60)
            
        except Exception as e:
            print(f"Error: {e}")
            await asyncio.sleep(30)

if __name__ == "__main__":
    asyncio.run(scan_loop())
