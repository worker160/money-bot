import discord
from discord.ext import commands
import sqlite3
import random
import asyncio
import datetime
import time
from typing import Optional

# Bot setup - prefix '!' (you can change it)
intents = discord.Intents.default()
intents.members = True
intents.message_content = True
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)

# Database setup
def init_db():
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY,
                  wallet INTEGER DEFAULT 0,
                  bank INTEGER DEFAULT 0,
                  last_daily INTEGER DEFAULT 0,
                  last_work INTEGER DEFAULT 0)''')
    c.execute('''CREATE TABLE IF NOT EXISTS inventory
                 (user_id INTEGER,
                  item TEXT,
                  quantity INTEGER DEFAULT 1,
                  PRIMARY KEY (user_id, item))''')
    c.execute('''CREATE TABLE IF NOT EXISTS shop
                 (item TEXT PRIMARY KEY,
                  price INTEGER,
                  description TEXT)''')
    conn.commit()
    conn.close()

# Helper functions
def get_balance(user_id: int) -> dict:
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("SELECT wallet, bank FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    if row:
        return {"wallet": row[0], "bank": row[1]}
    return {"wallet": 0, "bank": 0}

def update_balance(user_id: int, wallet: Optional[int] = None, bank: Optional[int] = None):
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO users (user_id) VALUES (?)", (user_id,))
    if wallet is not None:
        c.execute("UPDATE users SET wallet = ? WHERE user_id = ?", (wallet, user_id))
    if bank is not None:
        c.execute("UPDATE users SET bank = ? WHERE user_id = ?", (bank, user_id))
    conn.commit()
    conn.close()

def get_inventory(user_id: int) -> dict:
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("SELECT item, quantity FROM inventory WHERE user_id = ?", (user_id,))
    items = {row[0]: row[1] for row in c.fetchall()}
    conn.close()
    return items

def add_to_inventory(user_id: int, item: str, qty: int = 1):
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO inventory (user_id, item, quantity) VALUES (?, ?, 0)", (user_id, item))
    c.execute("UPDATE inventory SET quantity = quantity + ? WHERE user_id = ? AND item = ?", (qty, user_id, item))
    conn.commit()
    conn.close()

def remove_from_inventory(user_id: int, item: str, qty: int = 1) -> bool:
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("SELECT quantity FROM inventory WHERE user_id = ? AND item = ?", (user_id, item))
    row = c.fetchone()
    if not row or row[0] < qty:
        conn.close()
        return False
    c.execute("UPDATE inventory SET quantity = quantity - ? WHERE user_id = ? AND item = ?", (qty, user_id, item))
    c.execute("DELETE FROM inventory WHERE user_id = ? AND item = ? AND quantity <= 0", (user_id, item))
    conn.commit()
    conn.close()
    return True

def get_cooldown(user_id: int, key: str) -> int:
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute(f"SELECT last_{key} FROM users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0

def set_cooldown(user_id: int, key: str, timestamp: int):
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute(f"UPDATE users SET last_{key} = ? WHERE user_id = ?", (timestamp, user_id))
    conn.commit()
    conn.close()

def get_shop_items() -> dict:
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("SELECT item, price, description FROM shop")
    items = {row[0]: {"price": row[1], "desc": row[2]} for row in c.fetchall()}
    conn.close()
    return items

# Bot ready
@bot.event
async def on_ready():
    init_db()
    print(f'Logged in as {bot.user} | Economy bot ready')

# 1. balance [user]
@bot.command(name='balance', aliases=['bal', 'money'])
async def balance(ctx, member: discord.Member = None):
    target = member or ctx.author
    bal = get_balance(target.id)
    await ctx.send(f"**{target.name}'s balance**\nWallet: {bal['wallet']:,} coins\nBank: {bal['bank']:,} coins")

# 2. daily
@bot.command()
@commands.cooldown(1, 86400, commands.BucketType.user)  # 24 hours
async def daily(ctx):
    reward = random.randint(300, 1200)
    bal = get_balance(ctx.author.id)
    update_balance(ctx.author.id, wallet=bal['wallet'] + reward)
    await ctx.send(f"You claimed your daily reward: **{reward:,}** coins! New wallet: **{bal['wallet'] + reward:,}**")

# 3. work
@bot.command()
@commands.cooldown(1, 3600, commands.BucketType.user)  # 1 hour
async def work(ctx):
    earnings = random.randint(80, 450)
    bal = get_balance(ctx.author.id)
    update_balance(ctx.author.id, wallet=bal['wallet'] + earnings)
    jobs = ["delivered packages", "cleaned cars", "walked dogs", "mowed lawns", "sold lemonade"]
    await ctx.send(f"You {random.choice(jobs)} and earned **{earnings:,}** coins!")

# 4. beg
@bot.command()
@commands.cooldown(1, 300, commands.BucketType.user)  # 5 min
async def beg(ctx):
    if random.random() < 0.35:
        amount = random.randint(20, 120)
        bal = get_balance(ctx.author.id)
        update_balance(ctx.author.id, wallet=bal['wallet'] + amount)
        await ctx.send(f"Someone felt generous and gave you **{amount:,}** coins.")
    else:
        await ctx.send("Nobody gave you anything... try again later.")

# 5. deposit
@bot.command(aliases=['dep'])
async def deposit(ctx, amount: str):
    bal = get_balance(ctx.author.id)
    if amount.lower() == 'all':
        amt = bal['wallet']
    else:
        try:
            amt = int(amount)
        except:
            return await ctx.send("Invalid amount.")
    if amt <= 0 or amt > bal['wallet']:
        return await ctx.send("You don't have that much in your wallet.")
    update_balance(ctx.author.id, wallet=bal['wallet'] - amt, bank=bal['bank'] + amt)
    await ctx.send(f"Deposited **{amt:,}** coins to your bank.")

# 6. withdraw
@bot.command(aliases=['with'])
async def withdraw(ctx, amount: str):
    bal = get_balance(ctx.author.id)
    if amount.lower() == 'all':
        amt = bal['bank']
    else:
        try:
            amt = int(amount)
        except:
            return await ctx.send("Invalid amount.")
    if amt <= 0 or amt > bal['bank']:
        return await ctx.send("You don't have that much in your bank.")
    update_balance(ctx.author.id, wallet=bal['wallet'] + amt, bank=bal['bank'] - amt)
    await ctx.send(f"Withdrew **{amt:,}** coins to your wallet.")

# 7. send / give
@bot.command(aliases=['pay', 'give'])
async def send(ctx, member: discord.Member, amount: int):
    if amount <= 0:
        return await ctx.send("Amount must be positive.")
    if member == ctx.author:
        return await ctx.send("Can't send to yourself.")
    bal = get_balance(ctx.author.id)
    if amount > bal['wallet']:
        return await ctx.send("Not enough in wallet.")
    update_balance(ctx.author.id, wallet=bal['wallet'] - amount)
    recv_bal = get_balance(member.id)
    update_balance(member.id, wallet=recv_bal['wallet'] + amount)
    await ctx.send(f"Sent **{amount:,}** coins to {member.mention}.")

# 8. shop
@bot.command()
async def shop(ctx):
    items = get_shop_items()
    if not items:
        return await ctx.send("The shop is empty right now.")
    embed = discord.Embed(title="Server Shop", color=0x00aa00)
    for item, data in items.items():
        embed.add_field(name=f"{item} - {data['price']:,} coins", value=data['desc'] or "No description", inline=False)
    await ctx.send(embed=embed)

# 9. buy
@bot.command()
async def buy(ctx, *, item: str):
    items = get_shop_items()
    item = item.lower()
    if item not in items:
        return await ctx.send("That item isn't in the shop.")
    data = items[item]
    bal = get_balance(ctx.author.id)
    if bal['wallet'] < data['price']:
        return await ctx.send("You can't afford that.")
    update_balance(ctx.author.id, wallet=bal['wallet'] - data['price'])
    add_to_inventory(ctx.author.id, item)
    await ctx.send(f"You bought **{item}** for **{data['price']:,}** coins!")

# 10. inventory / inv
@bot.command(aliases=['inv', 'items'])
async def inventory(ctx, member: discord.Member = None):
    target = member or ctx.author
    inv = get_inventory(target.id)
    if not inv:
        return await ctx.send(f"{target.name} has no items.")
    embed = discord.Embed(title=f"{target.name}'s Inventory", color=0x0099ff)
    for item, qty in inv.items():
        embed.add_field(name=item.capitalize(), value=f"×{qty}", inline=True)
    await ctx.send(embed=embed)

# 11. rob
@bot.command()
@commands.cooldown(1, 1800, commands.BucketType.user)  # 30 min
async def rob(ctx, member: discord.Member):
    if member == ctx.author:
        return await ctx.send("Can't rob yourself.")
    victim_bal = get_balance(member.id)
    if victim_bal['wallet'] < 50:
        return await ctx.send("They don't have enough to rob.")
    if random.random() < 0.4:  # 40% success
        stolen = random.randint(30, min(300, victim_bal['wallet'] // 2))
        robber_bal = get_balance(ctx.author.id)
        update_balance(ctx.author.id, wallet=robber_bal['wallet'] + stolen)
        update_balance(member.id, wallet=victim_bal['wallet'] - stolen)
        await ctx.send(f"Success! Stole **{stolen:,}** coins from {member.mention}!")
    else:
        fine = random.randint(50, 200)
        robber_bal = get_balance(ctx.author.id)
        update_balance(ctx.author.id, wallet=max(0, robber_bal['wallet'] - fine))
        await ctx.send(f"Got caught! Paid **{fine:,}** coin fine.")

# 12-16. Simple gambling: coinflip, dice, slots, blackjack, rps
@bot.command()
async def coinflip(ctx, bet: int, side: str):
    if bet <= 0:
        return await ctx.send("Bet must be positive.")
    bal = get_balance(ctx.author.id)
    if bet > bal['wallet']:
        return await ctx.send("Not enough coins.")
    side = side.lower()
    if side not in ['heads', 'tails']:
        return await ctx.send("Choose heads or tails.")
    result = random.choice(['heads', 'tails'])
    if result == side:
        update_balance(ctx.author.id, wallet=bal['wallet'] + bet)
        await ctx.send(f"**{result.capitalize()}**! You won **{bet:,}** coins!")
    else:
        update_balance(ctx.author.id, wallet=bal['wallet'] - bet)
        await ctx.send(f"**{result.capitalize()}**... You lost **{bet:,}** coins.")

@bot.command()
async def dice(ctx, bet: int):
    if bet <= 0: return await ctx.send("Bet must be positive.")
    bal = get_balance(ctx.author.id)
    if bet > bal['wallet']: return await ctx.send("Not enough coins.")
    roll = random.randint(1, 6)
    if roll >= 4:
        win = bet * 2
        update_balance(ctx.author.id, wallet=bal['wallet'] + bet)
        await ctx.send(f"Rolled **{roll}** → You win **{bet:,}** coins!")
    else:
        update_balance(ctx.author.id, wallet=bal['wallet'] - bet)
        await ctx.send(f"Rolled **{roll}** → You lose **{bet:,}** coins.")

# ... you can add more like slots, higher/lower, etc.

# 17. leaderboard / lb
@bot.command(aliases=['lb', 'rich', 'richest'])
async def leaderboard(ctx):
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("SELECT user_id, wallet + bank AS total FROM users ORDER BY total DESC LIMIT 10")
    rows = c.fetchall()
    conn.close()
    if not rows:
        return await ctx.send("No users in economy yet.")
    embed = discord.Embed(title="Economy Leaderboard", color=0xffd700)
    for i, (uid, total) in enumerate(rows, 1):
        user = await bot.fetch_user(uid)
        embed.add_field(name=f"{i}. {user.name}", value=f"{total:,} coins", inline=False)
    await ctx.send(embed=embed)

# 18-20. Admin: addcoins, removecoins, resetuser
@bot.command()
@commands.has_permissions(administrator=True)
async def addcoins(ctx, member: discord.Member, amount: int):
    if amount <= 0: return await ctx.send("Amount must be positive.")
    bal = get_balance(member.id)
    update_balance(member.id, wallet=bal['wallet'] + amount)
    await ctx.send(f"Added **{amount:,}** coins to {member.mention}.")

@bot.command()
@commands.has_permissions(administrator=True)
async def removecoins(ctx, member: discord.Member, amount: int):
    if amount <= 0: return await ctx.send("Amount must be positive.")
    bal = get_balance(member.id)
    new_wallet = max(0, bal['wallet'] - amount)
    update_balance(member.id, wallet=new_wallet)
    await ctx.send(f"Removed **{amount:,}** coins from {member.mention}.")

@bot.command()
@commands.has_permissions(administrator=True)
async def resetuser(ctx, member: discord.Member):
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("DELETE FROM users WHERE user_id = ?", (member.id,))
    c.execute("DELETE FROM inventory WHERE user_id = ?", (member.id,))
    conn.commit()
    conn.close()
    await ctx.send(f"Reset economy data for {member.mention}.")

# 21-25. Admin shop management: additem, removeitem, edititemprice, etc.
@bot.command()
@commands.has_permissions(administrator=True)
async def additem(ctx, item: str, price: int, *, description: str = "No description"):
    item = item.lower()
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO shop (item, price, description) VALUES (?, ?, ?)", (item, price, description))
    conn.commit()
    conn.close()
    await ctx.send(f"Added/updated **{item}** for **{price:,}** coins.")

@bot.command()
@commands.has_permissions(administrator=True)
async def removeitem(ctx, *, item: str):
    item = item.lower()
    conn = sqlite3.connect('economy.db')
    c = conn.cursor()
    c.execute("DELETE FROM shop WHERE item = ?", (item,))
    conn.commit()
    conn.close()
    await ctx.send(f"Removed **{item}** from shop.")

# More admin: setprice, etc. can be added similarly

# 26. use (use an item from inventory)
@bot.command()
async def use(ctx, *, item: str):
    item = item.lower()
    if not remove_from_inventory(ctx.author.id, item):
        return await ctx.send("You don't have that item.")
    await ctx.send(f"You used **{item}**! (custom effect not implemented - add your own logic here)")

# 27. giveitem
@bot.command()
async def giveitem(ctx, member: discord.Member, qty: int, *, item: str):
    item = item.lower()
    if qty <= 0: return await ctx.send("Quantity must be positive.")
    if not remove_from_inventory(ctx.author.id, item, qty):
        return await ctx.send("You don't have enough of that item.")
    add_to_inventory(member.id, item, qty)
    await ctx.send(f"Gave **{qty}x {item}** to {member.mention}.")

# 28. sellitem (simple - half price)
@bot.command()
async def sell(ctx, qty: int, *, item: str):
    item = item.lower()
    if qty <= 0: return await ctx.send("Quantity must be positive.")
    shop = get_shop_items()
    if item not in shop:
        return await ctx.send("That item can't be sold (not in shop).")
    if not remove_from_inventory(ctx.author.id, item, qty):
        return await ctx.send("You don't have enough.")
    price = shop[item]['price'] // 2 * qty
    bal = get_balance(ctx.author.id)
    update_balance(ctx.author.id, wallet=bal['wallet'] + price)
    await ctx.send(f"Sold **{qty}x {item}** for **{price:,}** coins.")

# 29. hourly
@bot.command()
@commands.cooldown(1, 3600, commands.BucketType.user)
async def hourly(ctx):
    reward = random.randint(150, 600)
    bal = get_balance(ctx.author.id)
    update_balance(ctx.author.id, wallet=bal['wallet'] + reward)
    await ctx.send(f"Hourly reward claimed: **{reward:,}** coins!")

# 30. weekly
@bot.command()
@commands.cooldown(1, 604800, commands.BucketType.user)  # 7 days
async def weekly(ctx):
    reward = random.randint(1000, 5000)
    bal = get_balance(ctx.author.id)
    update_balance(ctx.author.id, wallet=bal['wallet'] + reward)
    await ctx.send(f"Weekly reward claimed: **{reward:,}** coins!")

# 31. monthly (extra)
@bot.command()
@commands.cooldown(1, 2592000, commands.BucketType.user)  # ~30 days
async def monthly(ctx):
    reward = random.randint(5000, 20000)
    bal = get_balance(ctx.author.id)
    update_balance(ctx.author.id, wallet=bal['wallet'] + reward)
    await ctx.send(f"Monthly reward claimed: **{reward:,}** coins!")

# 32. profile (simple balance + inv count)
@bot.command()
async def profile(ctx, member: discord.Member = None):
    target = member or ctx.author
    bal = get_balance(target.id)
    inv = get_inventory(target.id)
    embed = discord.Embed(title=f"{target.name}'s Profile", color=0x2ecc71)
    embed.add_field(name="Wallet", value=f"{bal['wallet']:,}", inline=True)
    embed.add_field(name="Bank", value=f"{bal['bank']:,}", inline=True)
    embed.add_field(name="Net Worth", value=f"{bal['wallet'] + bal['bank']:,}", inline=True)
    embed.add_field(name="Items", value=str(len(inv)), inline=True)
    await ctx.send(embed=embed)

# Run the bot (replace with your token)
# bot.run("MTQ3ODk4NDY5MTU2NTQ2MTUyNg.GMXPsz.c1QQ0H1G7ZbvvsKNgeMJqf92JicXVG0bbgC0qQ")
