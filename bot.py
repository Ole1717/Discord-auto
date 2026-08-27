import os
import json
import base64
from pathlib import Path

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

DATA_FILE = Path("data.json")

def load_data():
    if DATA_FILE.exists():
        try:
            return json.loads(DATA_FILE.read_text())
        except:
            pass
    return {"users": {}}

data = load_data()

def save_data():
    DATA_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2)
    )

def user_data(user_id):
    uid = str(user_id)
    if uid not in data["users"]:
        data["users"][uid] = {
            "ai_key": "",
            "ai_base": "https://api.openai.com/v1",
            "model": "",
            "github_token": "",
            "repo": "",
            "chats": {},
            "current_chat": "default"
        }
        data["users"][uid]["chats"]["default"] = []
        save_data()
    return data["users"][uid]


intents = discord.Intents.default()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)


async def ai_request(user, messages):
    cfg = user_data(user.id)

    if not cfg["ai_key"]:
        return "❌ Сначала подключи AI через `/ai_key`."

    if not cfg["model"]:
        return "❌ Сначала выбери модель через `/models`."

    url = cfg["ai_base"].rstrip("/") + "/chat/completions"

    headers = {
        "Authorization": f"Bearer {cfg['ai_key']}",
        "Content-Type": "application/json"
    }

    payload = {
        "model": cfg["model"],
        "messages": messages
    }

    async with aiohttp.ClientSession() as session:
        async with session.post(
            url,
            headers=headers,
            json=payload,
            timeout=120
        ) as r:

            text = await r.text()

            if r.status != 200:
                return f"❌ AI API ошибка {r.status}:\n{text[:1500]}"

            try:
                obj = json.loads(text)
                return obj["choices"][0]["message"]["content"]
            except:
                return f"❌ Не удалось разобрать ответ AI:\n{text[:1500]}"


@bot.event
async def on_ready():
    try:
        await bot.tree.sync()
    except Exception as e:
        print("Sync error:", e)

    print(f"Bot online: {bot.user}")


@bot.tree.command(name="ai_key", description="Подключить AI API ключ")
@app_commands.describe(key="Твой API ключ")
async def ai_key(interaction: discord.Interaction, key: str):

    cfg = user_data(interaction.user.id)
    cfg["ai_key"] = key
    save_data()

    await interaction.response.send_message(
        "✅ AI API ключ сохранён.",
        ephemeral=True
    )


@bot.tree.command(name="ai_url", description="Изменить адрес AI API")
@app_commands.describe(url="Например https://api.openai.com/v1")
async def ai_url(interaction: discord.Interaction, url: str):

    cfg = user_data(interaction.user.id)
    cfg["ai_base"] = url.rstrip("/")
    save_data()

    await interaction.response.send_message(
        f"✅ AI API:\n`{cfg['ai_base']}`",
        ephemeral=True
    )


@bot.tree.command(name="models", description="Получить доступные AI модели")
async def models(interaction: discord.Interaction):

    await interaction.response.defer(ephemeral=True)

    cfg = user_data(interaction.user.id)

    if not cfg["ai_key"]:
        await interaction.followup.send(
            "❌ Сначала используй `/ai_key`.",
            ephemeral=True
        )
        return

    url = cfg["ai_base"].rstrip("/") + "/models"

    headers = {
        "Authorization": f"Bearer {cfg['ai_key']}"
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(
            url,
            headers=headers,
            timeout=60
        ) as r:

            text = await r.text()

            if r.status != 200:
                await interaction.followup.send(
                    f"❌ Ошибка {r.status}:\n{text[:1500]}",
                    ephemeral=True
                )
                return

            try:
                obj = json.loads(text)
                models_list = [
                    x.get("id")
                    for x in obj.get("data", [])
                    if x.get("id")
                ]

                models_list.sort()

                if not models_list:
                    await interaction.followup.send(
                        "❌ API не вернуло модели.",
                        ephemeral=True
                    )
                    return

                # Discord ограничивает длину сообщения
                output = "\n".join(
                    f"`{m}`" for m in models_list[:100]
                )

                await interaction.followup.send(
                    "📋 **Доступные модели:**\n\n" + output +
                    "\n\nВыбери модель командой `/model`.",
                    ephemeral=True
                )

            except Exception as e:
                await interaction.followup.send(
                    f"❌ Ошибка разбора моделей: {e}",
                    ephemeral=True
                )


@bot.tree.command(name="model", description="Выбрать AI модель")
@app_commands.describe(model="ID модели из /models")
async def model(interaction: discord.Interaction, model: str):

    cfg = user_data(interaction.user.id)
    cfg["model"] = model
    save_data()

    await interaction.response.send_message(
        f"✅ Выбрана модель:\n`{model}`",
        ephemeral=True
    )


@bot.tree.command(name="newchat", description="Создать новый чат")
@app_commands.describe(name="Название нового чата")
async def newchat(interaction: discord.Interaction, name: str):

    cfg = user_data(interaction.user.id)

    if name in cfg["chats"]:
        await interaction.response.send_message(
            "❌ Такой чат уже существует.",
            ephemeral=True
        )
        return

    cfg["chats"][name] = []
    cfg["current_chat"] = name
    save_data()

    await interaction.response.send_message(
        f"✅ Создан чат **{name}** и выбран.",
        ephemeral=True
    )


@bot.tree.command(name="chats", description="Показать историю чатов")
async def chats(interaction: discord.Interaction):

    cfg = user_data(interaction.user.id)

    names = list(cfg["chats"].keys())

    await interaction.response.send_message(
        "💬 **Твои чаты:**\n\n" +
        "\n".join(f"• `{x}`" for x in names) +
        f"\n\nТекущий: `{cfg['current_chat']}`",
        ephemeral=True
    )


@bot.tree.command(name="chat", description="Поговорить с AI")
@app_commands.describe(message="Сообщение для AI")
async def chat(interaction: discord.Interaction, message: str):

    await interaction.response.defer()

    cfg = user_data(interaction.user.id)
    chat_name = cfg["current_chat"]
    history = cfg["chats"].setdefault(chat_name, [])

    history.append({
        "role": "user",
        "content": message
    })

    # Ограничиваем историю, чтобы запрос не разрастался бесконечно
    messages = history[-30:]

    answer = await ai_request(
        interaction.user,
        messages
    )

    history.append({
        "role": "assistant",
        "content": answer
    })

    save_data()

    if len(answer) <= 1900:
        await interaction.followup.send(answer)
    else:
        for i in range(0, len(answer), 1900):
            await interaction.followup.send(
                answer[i:i + 1900]
            )


@bot.tree.command(name="github_token", description="Подключить GitHub token")
@app_commands.describe(token="GitHub Personal Access Token")
async def github_token(
    interaction: discord.Interaction,
    token: str
):

    cfg = user_data(interaction.user.id)
    cfg["github_token"] = token
    save_data()

    await interaction.response.send_message(
        "✅ GitHub подключён.",
        ephemeral=True
    )


@bot.tree.command(name="repo", description="Указать GitHub репозиторий")
@app_commands.describe(repository="Например Ole1717/Discord-auto")
async def repo(
    interaction: discord.Interaction,
    repository: str
):

    cfg = user_data(interaction.user.id)
    cfg["repo"] = repository
    save_data()

    await interaction.response.send_message(
        f"✅ Репозиторий установлен:\n`{repository}`",
        ephemeral=True
    )


async def github_get_file(cfg, path):

    if not cfg["github_token"]:
        return None, "❌ Сначала `/github_token`."

    if not cfg["repo"]:
        return None, "❌ Сначала `/repo`."

    url = (
        f"https://api.github.com/repos/"
        f"{cfg['repo']}/contents/{path}"
    )

    headers = {
        "Authorization": f"Bearer {cfg['github_token']}",
        "Accept": "application/vnd.github+json"
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(
            url,
            headers=headers
        ) as r:

            text = await r.text()

            if r.status != 200:
                return None, f"❌ GitHub {r.status}:\n{text[:1000]}"

            obj = json.loads(text)

            content = base64.b64decode(
                obj["content"].replace("\n", "")
            ).decode("utf-8", errors="replace")

            return {
                "content": content,
                "sha": obj["sha"]
            }, None


@bot.tree.command(name="read", description="Прочитать файл GitHub")
@app_commands.describe(path="Путь к файлу")
async def read(
    interaction: discord.Interaction,
    path: str
):

    await interaction.response.defer(ephemeral=True)

    cfg = user_data(interaction.user.id)

    result, error = await github_get_file(cfg, path)

    if error:
        await interaction.followup.send(error, ephemeral=True)
        return

    content = result["content"]

    if len(content) > 1800:
        content = content[:1800] + "\n..."

    await interaction.followup.send(
        f"📄 `{path}`\n```text\n{content}\n```",
        ephemeral=True
    )


@bot.tree.command(name="github", description="Показать настройки GitHub")
async def github(interaction: discord.Interaction):

    cfg = user_data(interaction.user.id)

    await interaction.response.send_message(
        "🐙 **GitHub**\n\n"
        f"Token: {'✅' if cfg['github_token'] else '❌'}\n"
        f"Repo: `{cfg['repo'] or 'не выбран'}`",
        ephemeral=True
    )


TOKEN = os.getenv("DISCORD_TOKEN")

if not TOKEN:
    print("❌ Не найден DISCORD_TOKEN")
    print("Создай переменную окружения DISCORD_TOKEN")
else:
    bot.run(TOKEN)
