"""Points the Telegram bot at the deployed webhook. Reads the token from Parameter Store.

Usage: uv run --project backend python infra/bot.py
"""

import boto3
import httpx

stack = boto3.client("cloudformation").describe_stacks(StackName="silsila")["Stacks"][0]
url = next(o["OutputValue"] for o in stack["Outputs"] if o["OutputKey"] == "Url")
found = boto3.client("ssm").get_parameters_by_path(Path="/silsila", WithDecryption=True)["Parameters"]
secrets = {p["Name"].rsplit("/", 1)[1]: p["Value"] for p in found}


def call(method: str, **body) -> None:
    answer = httpx.post(f"https://api.telegram.org/bot{secrets['TELEGRAM_TOKEN']}/{method}", json=body, timeout=20).json()
    print(method, "ok" if answer["ok"] else answer["description"])


call("setWebhook", url=f"{url}/telegram", secret_token=secrets["TELEGRAM_SECRET"], allowed_updates=["message"], max_connections=10)
call("setMyCommands", commands=[
    {"command": "start", "description": "Share where you are and begin"},
    {"command": "language", "description": "भाषा बदलें · Change language"},
    {"command": "stop", "description": "Leave, and delete my details"},
])  # fmt: skip
call("setMyShortDescription", short_description="Your spare jacket can start a chain that warms a whole lane.")
call("setMyDescription", description=(
    "Silsila passes warm clothes from one person to the next. You give yours away only after yours has arrived. "
    "Others see only your first name and rough area.\n\n"
    "Hindi, Hinglish, English, मराठी, ਪੰਜਾਬੀ, বাংলা, ગુજરાતી"
))  # fmt: skip
