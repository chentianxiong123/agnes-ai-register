import requests
import json
import time
import re
import random
import string
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

REGISTER_COUNT = 10
THREAD_COUNT = 1
TOKEN_NAME = "auto"

# Mail.tm API（免费，无需注册）
MAIL_BASE_URL = "https://api.mail.tm"

AGNES_BASE_URL = "https://platform-backend.agnes-ai.com"
AGNES_HEADERS = {
    "accept": "*/*",
    "accept-encoding": "gzip, deflate, br, zstd",
    "accept-language": "zh-CN,zh;q=0.9,en-US;q=0.8",
    "cache-control": "no-cache",
    "content-type": "application/json",
    "origin": "https://platform.agnes-ai.com",
    "pragma": "no-cache",
    "referer": "https://platform.agnes-ai.com/",
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-site",
}

CSS_COLORS = frozenset({
    '000000', '111111', '222222', '333333', '444444', '555555',
    '666666', '777777', '888888', '999999', 'aaaaaa', 'bbbbbb',
    'cccccc', 'dddddd', 'eeeeee', 'ffffff',
})

lock = threading.Lock()


def rand_pwd(length=14):
    c = string.ascii_letters + string.digits
    while True:
        p = "".join(random.choices(c, k=length))
        if re.search(r"[A-Za-z]", p) and re.search(r"\d", p):
            return p + "Q"


def extract_code(subject, body):
    """从邮件内容中提取6位验证码"""
    if not body:
        return None

    # 优先匹配 verification 相关 class
    m = re.search(r'class=["\'][^"\']*verification[^"\']*["\'][^>]*>([^<]{6})<', body)
    if m and m.group(1).isdigit():
        return m.group(1)

    # 从所有文本中找6位数字，排除 CSS 颜色值
    all_text = f"{subject} {body}"
    for m in re.finditer(r'\b(\d{6})\b', all_text):
        if m.group(1) not in CSS_COLORS:
            return m.group(1)

    return None


def create_mailbox():
    """用 Mail.tm API 创建临时邮箱"""
    # 1. 获取可用域名
    resp = requests.get(f"{MAIL_BASE_URL}/domains", timeout=30)
    resp.raise_for_status()
    domains = resp.json()['hydra:member']
    domain = domains[0]['domain']

    # 2. 生成随机邮箱和密码
    username = ''.join(random.choices(string.ascii_lowercase + string.digits, k=12))
    email = f"{username}@{domain}"
    password = rand_pwd()

    # 3. 创建账号
    resp = requests.post(
        f"{MAIL_BASE_URL}/accounts",
        headers={"Content-Type": "application/json"},
        json={"address": email, "password": password},
        timeout=30,
    )
    resp.raise_for_status()

    # 4. 获取 token（用于后续读取邮件）
    resp = requests.post(
        f"{MAIL_BASE_URL}/token",
        headers={"Content-Type": "application/json"},
        json={"address": email, "password": password},
        timeout=30,
    )
    resp.raise_for_status()
    token = resp.json()['token']

    return email, password, token


def poll_code(auth_token, timeout=120, interval=3):
    """轮询 Mail.tm 获取验证码"""
    start = time.time()
    seen_ids = set()
    headers = {"Authorization": f"Bearer {auth_token}"}

    while time.time() - start < timeout:
        resp = requests.get(
            f"{MAIL_BASE_URL}/messages",
            headers=headers,
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        messages = data.get("hydra:member", [])

        for msg in messages:
            msg_id = msg.get("id")
            if not msg_id or msg_id in seen_ids:
                continue
            seen_ids.add(msg_id)

            # 读取邮件内容
            r2 = requests.get(
                f"{MAIL_BASE_URL}/messages/{msg_id}",
                headers=headers,
                timeout=30,
            )
            r2.raise_for_status()
            email_data = r2.json()

            subject = email_data.get("subject", "")
            body = email_data.get("text", "") or email_data.get("html", "") or ""

            code = extract_code(subject, body)
            if code:
                print(f"    [验证码] {code}")
                return code

        print(f"    [轮询] {int(time.time() - start)}s")
        time.sleep(interval)

    raise TimeoutError(f"验证码超时 ({timeout}s)")


def send_code(email):
    resp = requests.get(
        f"{AGNES_BASE_URL}/api/verification",
        headers={**AGNES_HEADERS, "x-user-language": "zh-CN"},
        params={"email": email, "purpose": "register"},
        timeout=30,
    )
    print(f"    [发送验证码] {resp.status_code}")
    resp.raise_for_status()


def do_register(email, password, code):
    resp = requests.post(
        f"{AGNES_BASE_URL}/api/user/register",
        headers={**AGNES_HEADERS, "x-user-language": "zh"},
        json={"email": email, "password": password, "password_confirm": password, "code": code},
        timeout=30,
    )
    print(f"    [注册] {resp.status_code}")
    resp.raise_for_status()


def do_login(email, password):
    resp = requests.post(
        f"{AGNES_BASE_URL}/api/user/login",
        headers={**AGNES_HEADERS, "x-user-language": "zh"},
        json={"username": email, "password": password},
        timeout=30,
    )
    print(f"    [登录] {resp.status_code}")
    resp.raise_for_status()
    data = resp.json()
    d = data.get("data", {})
    token = d.get("access_token") or d.get("token") or data.get("access_token") or data.get("token")
    if not token and isinstance(d, dict):
        for k, v in d.items():
            if isinstance(v, str) and len(v) > 15:
                token = v
                break
    return token


def create_key(auth_token):
    resp = requests.post(
        f"{AGNES_BASE_URL}/api/token",
        headers={**AGNES_HEADERS, "x-user-language": "zh-CN", "Authorization": f"Bearer {auth_token}"},
        json={"name": TOKEN_NAME},
        timeout=30,
    )
    print(f"    [创建Key] {resp.status_code}")
    resp.raise_for_status()
    data = resp.json()
    d = data.get("data", {})
    key = d.get("key") or data.get("key")
    return key


def save(accounts):
    jp = "accounts.json"
    tp = "keys.txt"
    old = []
    if os.path.exists(jp):
        try:
            with open(jp, "r", encoding="utf-8") as f:
                old = json.load(f)
        except Exception:
            old = []
    old.extend(accounts)
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(old, f, ensure_ascii=False, indent=2)

    keys = []
    if os.path.exists(tp):
        with open(tp, "r", encoding="utf-8") as f:
            keys = [l.strip() for l in f if l.strip()]
    keys.extend(a["key"] for a in accounts if a.get("key"))
    with open(tp, "w", encoding="utf-8") as f:
        f.write("\n".join(keys) + "\n" if keys else "")

    print(f"[保存] {jp}  {tp}")


def register_one(idx, total):
    tag = f"[{idx}/{total}]"
    print(f"{tag} 开始")
    try:
        email, password, mail_token = create_mailbox()
        print(f"{tag} 邮箱={email} 密码={password}")

        # 先发验证码
        send_code(email)

        # 等待几秒再轮询
        time.sleep(3)
        code = poll_code(mail_token)
        print(f"{tag} 验证码={code}")

        do_register(email, password, code)
        token = do_login(email, password)
        if not token:
            print(f"{tag} 登录Token为空，跳过")
            return None
        print(f"{tag} token={token[:40]}...")
        key = create_key(token)
        print(f"{tag} key={key}")
        print(f"{tag} 完成")
        return {"email": email, "password": password, "token": token, "key": key or "", "created_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    except Exception as e:
        print(f"{tag} 失败: {e}")
        return None


def run():
    accounts = []
    print(f"注册 {REGISTER_COUNT} 个账号, 线程 {THREAD_COUNT}")
    if THREAD_COUNT <= 1 or REGISTER_COUNT <= 1:
        for i in range(REGISTER_COUNT):
            r = register_one(i + 1, REGISTER_COUNT)
            if r:
                accounts.append(r)
            if i < REGISTER_COUNT - 1:
                time.sleep(random.randint(2, 5))
    else:
        with ThreadPoolExecutor(max_workers=THREAD_COUNT) as ex:
            fts = {ex.submit(register_one, i + 1, REGISTER_COUNT): i + 1 for i in range(REGISTER_COUNT)}
            for ft in as_completed(fts):
                idx = fts[ft]
                try:
                    r = ft.result()
                    if r:
                        with lock:
                            accounts.append(r)
                        print(f"[结果] #{idx} 成功")
                    else:
                        print(f"[结果] #{idx} 失败")
                except Exception as e:
                    print(f"[结果] #{idx} 异常: {e}")
    if accounts:
        save(accounts)
    print(f"完成 {len(accounts)}/{REGISTER_COUNT}")


if __name__ == "__main__":
    run()