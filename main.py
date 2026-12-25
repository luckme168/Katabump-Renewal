#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import json
import time
import subprocess
import requests
from urllib.parse import parse_qs, urlparse
from seleniumbase import SB

TG_CHAT_ID   = os.environ.get("TG_CHAT_ID") or ""
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN") or ""

BASE_URL = "https://dashboard.katabump.com"

def load_accounts():
    raw = os.environ.get("USERS_JSON", "")
    if not raw:
        email = os.environ.get("KATABUMP_EMAIL", "")
        pwd   = os.environ.get("KATABUMP_PASSWORD", "")
        if email:
            return [{"email": email, "password": pwd}]
        print("❌ 未配置 USERS_JSON 或 KATABUMP_EMAIL/KATABUMP_PASSWORD")
        return []
    try:
        users = json.loads(raw)
        accounts = []
        for u in users:
            accounts.append({
                "email": u.get("username") or u.get("email") or "",
                "password": u.get("password") or "",
            })
        return [a for a in accounts if a["email"]]
    except Exception as e:
        print(f"❌ USERS_JSON 解析失败: {e}")
        return []

ACCOUNTS = load_accounts()
CURRENT_EMAIL = ""

def send_tg_message(status_icon, status_text, time_left=""):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        print("ℹ️ 未配置 TG_BOT_TOKEN 或 TG_CHAT_ID，跳过 Telegram 推送。")
        return
    local_time = time.gmtime(time.time() + 8 * 3600)
    current_time_str = time.strftime("%Y-%m-%d %H:%M:%S", local_time)
    email = CURRENT_EMAIL
    if '@' in email:
        name, domain = email.split('@', 1)
        if len(name) > 4:
            masked_email = f"{name[:2]}****{name[-2:]}@{domain}"
        else:
            masked_email = f"{name}@{domain}"
    else:
        masked_email = (email[:2] + '****') if email else "未知"
    detail = (time_left or "").strip()
    text = (
        f"🇫🇷 katabump 续期通知\n\n"
        f"{status_icon} {status_text}\n"
        f"👤 续期账户: {masked_email}\n"
        f"⏱️ 续期时间: {current_time_str}"
    )
    if detail:
        text += f"\n📋 详情: {detail}"
    url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TG_CHAT_ID, "text": text}
    try:
        r = requests.post(url, json=payload, timeout=10)
        if r.status_code == 200:
            print("📩 Telegram 通知发送成功！")
        else:
            print(f"⚠️ Telegram 通知发送失败: {r.text}")
    except Exception as e:
        print(f"⚠️ Telegram 通知发送异常: {e}")

# SeleniumBase execute_script requires a top-level JavaScript return.
# Turnstile widgets may be hosted entirely in a cross-origin iframe, so check
# iframe metadata as well as the hidden response field/container.
_EXISTS_JS = """
return !!(
    document.querySelector(
        'input[name="cf-turnstile-response"], textarea[name="cf-turnstile-response"], .cf-turnstile, [class*="cf-turnstile"]'
    ) ||
    Array.from(document.querySelectorAll('iframe')).some(function (frame) {
        var src = (frame.getAttribute('src') || '').toLowerCase();
        var title = (frame.getAttribute('title') || '').toLowerCase();
        return src.indexOf('challenges.cloudflare.com') !== -1 ||
               title.indexOf('cloudflare') !== -1 ||
               title.indexOf('turnstile') !== -1 ||
               title.indexOf('challenge') !== -1;
    })
);
"""

_SOLVED_JS = """
var responses = Array.from(document.querySelectorAll(
    'input[name="cf-turnstile-response"], textarea[name="cf-turnstile-response"]'
));
return responses.some(function (input) {
    return !!(input && input.value && input.value.length > 20);
});
"""

_TURNSTILE_FAILED_JS = """
var bodyText = (document.body && document.body.innerText || '').toLowerCase();
if (document.querySelector('.cf-turnstile-feedback')) return true;
if (bodyText.indexOf('please complete captcha') !== -1) return true;
if (bodyText.indexOf('captcha verification failed') !== -1) return true;
var frames = document.querySelectorAll('iframe');
for (var i = 0; i < frames.length; i++) {
    var src = (frames[i].getAttribute('src') || '').toLowerCase();
    if (src.indexOf('/failure') !== -1 || src.indexOf('feedback') !== -1) return true;
}
return false;
"""

_CAPTCHA_MESSAGE_JS = """
var bodyText = (document.body && document.body.innerText || '').toLowerCase();
return bodyText.indexOf('please complete captcha') !== -1 ||
       bodyText.indexOf('complete the captcha') !== -1 ||
       bodyText.indexOf('verify you are human') !== -1;
"""

TURNSTILE_BLOCKED = False

def _has_visible_desktop() -> bool:
    """Windows runners are interactive when run.cmd is launched in the logged-in desktop session."""
    if os.name == "nt":
        return True
    return bool(os.environ.get("DISPLAY"))

def _manual_turnstile_enabled() -> bool:
    return os.environ.get("MANUAL_TURNSTILE", "false").strip().lower() == "true"

def _manual_turnstile_timeout() -> int:
    try:
        return max(30, int(os.environ.get("MANUAL_TURNSTILE_TIMEOUT", "180")))
    except (TypeError, ValueError):
        return 180

def _turnstile_failed(sb) -> bool:
    try:
        return bool(sb.execute_script(_TURNSTILE_FAILED_JS))
    except Exception:
        return False

def _login_error_code(current_url: str) -> str:
    """Read the server-side login error code from the current URL."""
    try:
        values = parse_qs(urlparse(current_url).query).get("error", [])
        return (values[0] if values else "").strip().lower()
    except Exception:
        return ""

def _turnstile_auto_wait_seconds() -> int:
    try:
        return max(5, min(60, int(os.environ.get("TURNSTILE_AUTO_WAIT", "20"))))
    except (TypeError, ValueError):
        return 20

def handle_turnstile(sb) -> bool:
    """Accept only a token produced normally by Cloudflare; never click/bypass it."""
    global TURNSTILE_BLOCKED

    try:
        if sb.execute_script(_SOLVED_JS):
            print("✅ Turnstile token 已由页面正常生成")
            return True
    except Exception as exc:
        TURNSTILE_BLOCKED = True
        print(f"❌ 检查 Turnstile token 时发生异常：{exc}")
        return False

    if _turnstile_failed(sb):
        TURNSTILE_BLOCKED = True
        print("❌ Cloudflare 页面提示 CAPTCHA 未完成或验证失败；停止登录。")
        return False

    if not _manual_turnstile_enabled():
        # On a hosted runner, allow Cloudflare's non-interactive/managed flow
        # to issue a token naturally. An interactive checkbox cannot be
        # completed without a human, so do not submit the form without a token.
        timeout = _turnstile_auto_wait_seconds()
        print(f"⏳ 等待 Cloudflare 自动验证结果（最多 {timeout} 秒，不进行点击或绕过）...")
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if sb.execute_script(_SOLVED_JS):
                    print("✅ Cloudflare 自动验证已生成有效 token，继续登录。")
                    return True
                if _turnstile_failed(sb):
                    break
            except Exception as exc:
                print(f"⚠️ 检查 Cloudflare 状态时发生异常：{exc}")
                break
            time.sleep(1)
        TURNSTILE_BLOCKED = True
        print("❌ 云端 Runner 未获得有效 Turnstile token；不会提交 CAPTCHA 未完成的登录表单。")
        print("ℹ️ 当前验证需要交互式人工确认，GitHub 云端虚拟显示器无法代替真人完成。")
        return False

    if not _has_visible_desktop():
        TURNSTILE_BLOCKED = True
        print("❌ 人工验证模式未检测到可见桌面。")
        print("ℹ️ Windows 请从已登录桌面的 PowerShell 前台运行 run.cmd；Linux 请在图形桌面会话中启动 Runner。")
        return False

    timeout = _manual_turnstile_timeout()
    print("🧑‍💻 请在当前可见浏览器窗口中亲自完成 Cloudflare 验证。")
    print(f"⏳ 最多等待 {timeout} 秒；通过后脚本会自动继续登录。")
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        try:
            if sb.execute_script(_SOLVED_JS):
                print("✅ 检测到有效 Turnstile token，继续登录。")
                return True
            if _turnstile_failed(sb):
                TURNSTILE_BLOCKED = True
                print("❌ Cloudflare 返回验证失败；请检查页面提示后重新发起一次人工运行。")
                return False
        except Exception as exc:
            TURNSTILE_BLOCKED = True
            print(f"❌ 检查验证状态时浏览器发生异常：{exc}")
            return False
        time.sleep(1)

    TURNSTILE_BLOCKED = True
    print("❌ 等待人工验证超时；未提交登录表单。")
    return False

def _dump_turnstile_diag(sb):
    """Write safe, structured diagnostics without collecting form values/tokens."""
    try:
        os.makedirs("screenshots", exist_ok=True)
        raw = sb.execute_script("""
        return JSON.stringify((function () {
            var responseInputs = Array.from(document.querySelectorAll(
                'input[name="cf-turnstile-response"], textarea[name="cf-turnstile-response"]'
            ));
            var frames = Array.from(document.querySelectorAll('iframe')).map(function (frame) {
                var result = {title: frame.getAttribute('title') || ""};
                try {
                    var u = new URL(frame.getAttribute('src') || "", location.href);
                    result.host = u.hostname;
                    result.path = u.pathname;
                } catch (_) {
                    result.host = "";
                    result.path = "";
                }
                return result;
            });
            var bodyText = (document.body && document.body.innerText || "").toLowerCase();
            return {
                url: location.origin + location.pathname,
                title: document.title,
                turnstilePresent: !!(
                    document.querySelector(
                        'input[name="cf-turnstile-response"], textarea[name="cf-turnstile-response"], .cf-turnstile, [class*="cf-turnstile"]'
                    ) ||
                    frames.some(function (frame) {
                        return (frame.host || "").indexOf("challenges.cloudflare.com") !== -1 ||
                               /cloudflare|turnstile|challenge/i.test(frame.title);
                    })
                ),
                iframeCount: frames.length,
                cloudflareFrames: frames.filter(function (frame) {
                    return (frame.host || "").indexOf("cloudflare.com") !== -1 ||
                           /cloudflare|turnstile|challenge/i.test(frame.title);
                }),
                responseFieldPresent: responseInputs.length > 0,
                tokenPresent: responseInputs.some(function (input) {
                    return !!(input.value && input.value.length > 20);
                }),
                captchaMessagePresent: bodyText.indexOf("please complete captcha") !== -1 ||
                                       bodyText.indexOf("complete the captcha") !== -1,
                emailFieldPresent: !!document.querySelector('input[name="email"], input[name="Email"]'),
                passwordFieldPresent: !!document.querySelector('input[name="password"]')
            };
        })());
        """)
        if isinstance(raw, str):
            info = json.loads(raw)
        elif isinstance(raw, dict):
            info = raw
        else:
            info = {"diagnostic_error": "Browser script returned no value"}
        info.setdefault("current_url", sb.get_current_url())
        info.setdefault("page_title", sb.get_title() or "")
        with open("screenshots/turnstile_diag.json", "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False, indent=2)
        print("📄 Turnstile 诊断已写入 screenshots/turnstile_diag.json")
    except Exception as exc:
        print(f"⚠️ 导出 Turnstile 诊断异常: {exc}")

def _restart_proxy():
    if not os.path.exists("sing-box"):
        print("  （本环境无 sing-box 可执行文件，跳过代理节点切换）")
        return
    print("\n🔄 重启 sing-box 以切换代理节点...")
    subprocess.run(["pkill", "-9", "-f", "sing-box"], capture_output=True)
    time.sleep(2)
    log = open("singbox.log", "ab")
    try:
        subprocess.Popen(
            ["./sing-box", "run", "-c", "config.json"],
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
        )
    finally:
        log.close()
    time.sleep(26)
    try:
        with open("singbox.log", "rb") as f:
            lines = f.read().decode("utf-8", "ignore").splitlines()
        shown = 0
        for ln in lines[-40:]:
            if ("urltest" in ln or "selected" in ln or "node-" in ln) and shown < 5:
                print("   sing-box:", ln.strip())
                shown += 1
    except Exception:
        pass

def login(sb, email, password) -> bool:
    global TURNSTILE_BLOCKED
    print(f"🌐 打开登录页面: {BASE_URL}/auth/login")
    sb.open(BASE_URL + "/auth/login")
    manual_mode = _manual_turnstile_enabled()
    wait_seconds = _manual_turnstile_timeout() if manual_mode else 30
    if manual_mode:
        if not _has_visible_desktop():
            print("❌ 人工验证模式需要可见桌面；请在已登录的 Windows 或 Linux 桌面会话中前台启动 Runner。")
            return False
        print("🧑‍💻 如出现 Cloudflare 页面，请在可见浏览器中亲自完成验证。")
    print("⏳ 等待登录表单加载...")
    form_loaded = False
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        try:
            page_src = sb.get_page_source() or ""
            if 'name="email"' in page_src.lower():
                form_loaded = True
                print("✅ 登录表单已加载")
                break
        except Exception:
            pass
        time.sleep(1)
    if not form_loaded:
        TURNSTILE_BLOCKED = True
        print("❌ 登录表单未加载；Cloudflare 可能仍在等待验证，或拒绝了当前访问。")
        print(f"  当前 URL: {sb.get_current_url()}")
        print(f"  当前标题: {sb.get_title() or ''}")
        try:
            sb.save_screenshot("login_load_fail.png")
        except Exception:
            pass
        return False
    try:
        sb.wait_for_element('input[name="email"]', timeout=10)
    except Exception:
        try:
            sb.wait_for_element('input[name="Email"]', timeout=5)
        except Exception:
            print("❌ 页面未加载出登录表单")
            print(f"  当前 URL: {sb.get_current_url()}")
            print(f"  当前标题: {sb.get_title() or ''}")
            sb.save_screenshot("login_load_fail.png")
            return False
    print("🍪 关闭可能的 Cookie 弹窗...")
    try:
        for btn in sb.find_elements("button"):
            if "Accept" in (btn.text or ""):
                btn.click()
                time.sleep(0.5)
                break
    except Exception:
        pass
    print("📧 填写邮箱...")
    sb.type('input[name="email"]', email)
    time.sleep(0.3)
    print("🔑 填写密码...")
    sb.type('input[name="password"]', password)
    time.sleep(1)
    print("⏳ 等待 Turnstile 验证框出现...")
    ts_found = False
    for i in range(10):
        if sb.execute_script(_EXISTS_JS):
            ts_found = True
            print(f"✅ 检测到 Turnstile（{i+1}s）")
            break
        time.sleep(1)
    captcha_message = False
    try:
        captcha_message = bool(sb.execute_script(_CAPTCHA_MESSAGE_JS))
    except Exception:
        pass
    if ts_found:
        print("ℹ️ 已发现 Turnstile iframe/控件，等待页面验证结果...")
    elif captcha_message:
        print("ℹ️ 页面已显示 CAPTCHA 提示，等待页面验证结果...")
    else:
        print("ℹ️ 尚未检测到 Turnstile 控件")
    # Only proceed when the page has produced a valid token. On hosted runs,
    # handle_turnstile waits for a normal managed pass but never clicks.
    if ts_found or captcha_message or manual_mode:
        if not handle_turnstile(sb):
            print("❌ 登录界面的 Turnstile 验证未通过")
            _dump_turnstile_diag(sb)
            try:
                sb.save_screenshot("login_turnstile_fail.png")
            except Exception as e:
                print(f"⚠️ 保存失败截图异常: {e}")
            return False
    print("🖱️ 敲击回车提交表单...")
    sb.press_keys('input[name="password"]', '\n')
    print("⏳ 等待登录跳转...")
    for _ in range(12):
        time.sleep(1)
        cur_url = sb.get_current_url().split('?')[0].lower()
        page_title = sb.get_title() or ""
        if cur_url.startswith(f"{BASE_URL}/dashboard") or "dashboard | katabump" in page_title.lower():
            break
    cur_url = sb.get_current_url().split('?')[0].lower()
    page_title = sb.get_title() or ""
    if cur_url.startswith(f"{BASE_URL}/dashboard") or "dashboard | katabump" in page_title.lower():
        print(f"✅ 登录成功！(URL: {sb.get_current_url()}, Title: {page_title})")
        return True
    failed_url = sb.get_current_url()
    error_code = _login_error_code(failed_url)
    print(f"❌ 登录失败，页面未跳转到账户页。(URL: {failed_url}, Title: {page_title})")
    if error_code in ("captcha", "turnstile", "challenge"):
        TURNSTILE_BLOCKED = True
        print("❌ Katabump 服务端返回 CAPTCHA/Turnstile 错误。当前 GitHub-hosted Runner 无法接收真人交互验证；停止该账号的代理重试，避免对同一验证重复请求。")
        print("ℹ️ 这不是已确认的账号密码错误。需要网站提供适用于自动化/云端环境的官方登录方式，或由网站方调整该账号/IP 的验证策略。")
    elif error_code:
        print(f"ℹ️ 登录端返回错误代码：{error_code}")
    try:
        sb.save_screenshot("login_failed.png")
        _dump_turnstile_diag(sb)
    except Exception as exc:
        print(f"⚠️ 保存登录失败诊断时出错：{exc}")
    return False

def _read_alert(sb):
    try:
        el = sb.find_element("div.alert", timeout=4)
        return (el.text or "").strip()
    except Exception:
        return ""

def _goto_server_detail(sb) -> bool:
    print("\n🖥️  正在进入服务器续期页...")
    time.sleep(5)
    alert_text = _read_alert(sb)
    if alert_text and "can't renew" in alert_text.lower():
        print(f"ℹ️  页面顶部提示: {alert_text}")
        send_tg_message("ℹ️", "⚠️ 未到续期时间", alert_text)
        return False
    see_link = None
    try:
        see_link = sb.find_element('a[href*="/servers/edit?id="]', timeout=10)
        print(f"✅ 找到链接: {see_link.get_attribute('href')}")
    except Exception:
        print("❌ 未找到 /servers/edit?id= 链接")
        sb.save_screenshot("servers_page_fail.png")
        return False
    see_link.click()
    time.sleep(5)
    print(f"📄 当前页面: {sb.get_current_url()}")
    return True

def _open_renew_modal(sb) -> bool:
    print("\n🔄 查找 Renew 按钮...")
    try:
        renew_btn = sb.find_element('button[data-bs-target="#renew-modal"]', timeout=10)
    except Exception:
        try:
            renew_btn = sb.find_element('button.btn.btn-outline-primary', timeout=5)
        except Exception:
            print("  ❌ 未找到 Renew 按钮")
            return False
    sb.execute_script("""
        (function(){
            var btn = document.querySelector('button[data-bs-target="#renew-modal"]')
                     || document.querySelector('button.btn.btn-outline-primary');
            if (btn) btn.scrollIntoView({behavior:'smooth',block:'center'});
        })()
    """)
    time.sleep(0.8)
    renew_btn.click()
    print("🖱️ 已点击 Renew 按钮，等待模态框弹出...")
    time.sleep(3)
    try:
        sb.find_element('div.modal.show', timeout=5)
        print("✅ Renew 模态框已弹出")
        return True
    except Exception:
        print("⚠️ 模态框未弹出")
        return False

def _submit_first_renew(sb):
    """点击模态框内第一次 Renew 按钮"""
    print("🖱️  点击第一次 Renew 按钮...")
    try:
        submit = sb.find_element('div.modal.show button.btn-primary', timeout=5)
        submit.click()
    except Exception:
        sb.execute_script("""
            (function(){
                var m = document.querySelector('div.modal.show');
                if (!m) return;
                var bs = m.querySelectorAll('button');
                for (var i = 0; i < bs.length; i++)
                    if (/renew/i.test(bs[i].textContent)) { bs[i].click(); break; }
            })()
        """)
    time.sleep(3)

def _confirm_second_renew(sb):
    """处理二次确认弹窗：点第二次 Renew，然后等待被动 ALTCHA 自动完成"""
    print("\n🔄 检查是否有二次确认弹窗...")
    alert_text = _read_alert(sb)
    if alert_text and ("changing the server type" in alert_text.lower()
                       or "startup command" in alert_text.lower()):
        print(f"⚠️ 检测到确认弹窗，点击第二次 Renew...")
        clicked = False
        try:
            confirm_btn = sb.find_element('div.modal.show button.btn-primary', timeout=5)
            confirm_btn.click()
            clicked = True
            print("✅ 第二次点击 btn-primary")
        except Exception:
            pass
        if not clicked:
            sb.execute_script("""
                (function(){
                    var m = document.querySelector('div.modal.show') || document.body;
                    var bs = m.querySelectorAll('button');
                    for (var i = 0; i < bs.length; i++){
                        var t = (bs[i].textContent || '').toLowerCase();
                        if (t.includes('renew') || t.includes('confirm') ||
                            t.includes('ok') || t.includes('continue'))
                            { bs[i].click(); break; }
                    }
                })()
            """)
            print("✅ JS 第二次点击确认按钮")
    else:
        print("ℹ️ 无二次确认弹窗，继续等待...")
    print("⏳ 等待 30 秒（被动 ALTCHA 自动验证中）...")
    time.sleep(30)

def _check_renew_result(sb):
    print("\n📋 检查续期结果...")
    alert_text = _read_alert(sb)
    if not alert_text:
        time.sleep(3)
        alert_text = _read_alert(sb)
    if alert_text:
        print(f"📩 页面提示: {alert_text}")
        low = alert_text.lower()
        if "can't renew" in low or "unable" in low:
            send_tg_message("⏳", "未到续期时间", alert_text)
        elif any(kw in low for kw in ("renewed", "success", "extended")):
            send_tg_message("✅", "续期成功", alert_text)
        else:
            send_tg_message("ℹ️", "续期操作已执行", alert_text)
    else:
        print("ℹ️ 未检测到明确的提示框，可能续期操作未生效")
        send_tg_message("ℹ️", "续期操作已执行", "未检测到明确提示")

def renew_server(sb):
    print("\n" + "#" * 25)
    print("  开始自动续期流程")
    print("#" * 25)
    if not _goto_server_detail(sb):
        return
    if not _open_renew_modal(sb):
        return
    _submit_first_renew(sb)
    _confirm_second_renew(sb)
    _check_renew_result(sb)

def _run_account(sb_kwargs, email, pwd) -> bool:
    global CURRENT_EMAIL
    CURRENT_EMAIL = email
    print("🚀 启动浏览器...")
    try:
        with SB(**sb_kwargs) as sb:
            try:
                sb.open("https://api.ip.sb/ip")
                print(f"📍 当前出口IP: {sb.get_text('body')}")
            except Exception:
                pass
            if login(sb, email, pwd):
                renew_server(sb)
                return True
            print("\n❌ 登录失败，终止该账号续期操作。")
            detail = "Cloudflare/CAPTCHA 验证被网站拒绝，已停止重复尝试" if TURNSTILE_BLOCKED else "请检查登录错误代码与截图诊断"
            send_tg_message("❌", "登录失败", detail)
            return False
    except Exception as e:
        print(f"\n❌ 账号 {email} 处理异常: {e}")
        send_tg_message("❌", f"处理异常: {e}", "未知")
        return False

def main():
    global TURNSTILE_BLOCKED
    print("#" * 25)
    print("   katabump 自动登录续期")
    print("#" * 25)
    if not ACCOUNTS:
        print("❌ 没有可用的账号，退出。")
        raise SystemExit(1)
    IS_PROXY = os.environ.get("IS_PROXY", "false").lower() == "true"
    proxy_str = os.environ.get("PROXY_SERVER", "").strip() or "http://127.0.0.1:8080"
    sb_kwargs = {"headless": False, "chromium_arg": "--disable-dev-shm-usage"}
    if IS_PROXY:
        print(f"🔗 挂载代理: {proxy_str}")
        sb_kwargs["proxy"] = proxy_str
    else:
        print("🌐 未使用代理，直连访问（GitHub 机房 IP 容易被 Cloudflare Turnstile 判定失败，建议配置 PROXY_URL）")
    print(f"👥 共 {len(ACCOUNTS)} 个账号待处理")
    ok_count = 0
    max_attempts = int(os.environ.get("NODE_ATTEMPTS", "3"))
    for idx, acc in enumerate(ACCOUNTS, 1):
        email = acc["email"]
        pwd   = acc["password"]
        print("\n" + "=" * 25)
        print(f"  处理账号 {idx}/{len(ACCOUNTS)}: {email}")
        print("=" * 25)
        acc_ok = False
        for attempt in range(1, max_attempts + 1):
            print(f"  ── 节点尝试 {attempt}/{max_attempts} ──")
            if attempt > 1:
                _restart_proxy()
            TURNSTILE_BLOCKED = False
            if _run_account(sb_kwargs, email, pwd):
                acc_ok = True
                break
            if TURNSTILE_BLOCKED:
                print("ℹ️ Turnstile 验证问题不再通过切换代理自动重试。")
                break
        if acc_ok:
            ok_count += 1
        else:
            print(f"❌ 账号 {email} 所有节点尝试均失败")
            send_tg_message("❌", "节点尝试均失败", f"{max_attempts} 次不同代理节点")
    print("\n" + "#" * 25)
    print(f"  全部账号处理完毕: {ok_count}/{len(ACCOUNTS)} 成功")
    print("#" * 25)
    if ok_count < len(ACCOUNTS):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
