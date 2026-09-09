from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, ContextTypes
from sqlalchemy import select
from jobradar.config import settings
from jobradar.db.session import SessionLocal
from jobradar.db.models import User, SearchProfile
from jobradar.services.matching import rank_for_profile

async def start(update:Update, context:ContextTypes.DEFAULT_TYPE):
    s=SessionLocal(); tid=str(update.effective_user.id); u=s.scalar(select(User).where(User.telegram_id==tid))
    if not u: u=User(telegram_id=tid); s.add(u); s.commit(); s.refresh(u)
    p=s.scalar(select(SearchProfile).where(SearchProfile.user_id==u.id))
    s.close()
    if not p:
        await update.message.reply_text("Welcome to JobRadar by Mastr Buildr.\n\nCreate your first search with:\n/search Python Developer | Lagos | remote | 500000 | NGN | Python,Django,FastAPI\n\nThen use /jobs to get matches.")
    else: await update.message.reply_text("Your JobRadar profile is active. Use /jobs for matches or /profile to view it.")

async def search_cmd(update:Update, context:ContextTypes.DEFAULT_TYPE):
    text=" ".join(context.args).strip()
    parts=[x.strip() for x in text.split("|")]
    if len(parts)<6:
        await update.message.reply_text("Format:\n/search Role | Location | remote/onsite/any | salary_min | currency | skill1,skill2")
        return
    role,loc,remote,salary,currency,skills=parts[:6]
    try: salary=float(salary)
    except ValueError: salary=None
    s=SessionLocal(); tid=str(update.effective_user.id); u=s.scalar(select(User).where(User.telegram_id==tid))
    if not u: u=User(telegram_id=tid); s.add(u); s.commit(); s.refresh(u)
    p=s.scalar(select(SearchProfile).where(SearchProfile.user_id==u.id))
    if not p: p=SearchProfile(user_id=u.id,role=role,locations=loc,remote_preference=remote,salary_min=salary,salary_currency=currency,skills=skills); s.add(p)
    else: p.role=role; p.locations=loc; p.remote_preference=remote; p.salary_min=salary; p.salary_currency=currency; p.skills=skills
    s.commit(); s.close(); await update.message.reply_text("Search saved. Run /jobs to see your ranked matches.")

async def profile_cmd(update:Update, context:ContextTypes.DEFAULT_TYPE):
    s=SessionLocal(); u=s.scalar(select(User).where(User.telegram_id==str(update.effective_user.id))); p=s.scalar(select(SearchProfile).where(SearchProfile.user_id==u.id)) if u else None; s.close()
    if not p: await update.message.reply_text("No profile yet. Use /search."); return
    await update.message.reply_text(f"Role: {p.role}\nLocation: {p.locations}\nRemote: {p.remote_preference}\nSalary: {p.salary_min} {p.salary_currency}\nSkills: {p.skills}\nMinimum match: {p.min_match_score}%")

async def jobs_cmd(update:Update, context:ContextTypes.DEFAULT_TYPE):
    s=SessionLocal(); u=s.scalar(select(User).where(User.telegram_id==str(update.effective_user.id))); p=s.scalar(select(SearchProfile).where(SearchProfile.user_id==u.id)) if u else None; s.close()
    if not p: await update.message.reply_text("Create a profile first with /search."); return
    ranked=rank_for_profile(p.id,u.id,10)
    if not ranked: await update.message.reply_text("No matches above your threshold yet. Try lowering the threshold or broadening your search."); return
    for sc,j,r in ranked:
        kb=[[InlineKeyboardButton("Apply",url=j.canonical_url)]]
        await update.message.reply_text(f"🔥 {sc}% MATCH\n\n{j.title}\n🏢 {j.company}\n📍 {j.location or 'Not specified'}\n💰 {j.salary_min or '—'}–{j.salary_max or '—'} {j.salary_currency or ''}\n🕒 {j.posted_at or 'Unknown'}\n\nWhy: {'; '.join(r.reasons[:4])}\nQuality: {j.quality_score}%",reply_markup=InlineKeyboardMarkup(kb))

def build_app():
    if not settings.telegram_bot_token: raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    app=Application.builder().token(settings.telegram_bot_token).build(); app.add_handler(CommandHandler("start",start)); app.add_handler(CommandHandler("search",search_cmd)); app.add_handler(CommandHandler("profile",profile_cmd)); app.add_handler(CommandHandler("jobs",jobs_cmd)); return app
