#!/usr/bin/env python3
"""
Sync live AI subscription and verification channel quotes from public aggregators,
merge manually audited Claude Pro (KYC) & Claude Team datasets, and annotate every
listing with deterministic risk & warranty classifications.
"""

from __future__ import annotations

import html as html_lib
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CATEGORIES: list[dict[str, Any]] = [
    {
        "id": "claude-pro",
        "label": "Claude Pro / 过K",
        "officialRef": "US$20 / 月（约¥134 · 巴基斯坦iOS ¥119）",
        "aipriceSlug": "claude-pro",
        "hmdSlug": None,
        "note": "严格区分「已过 Persona KYC（过K）」与「仅免K（未过身份认证，切IP/重度使用随时弹K）」；低价iOS直充多为20件起购且弹K不保",
    },
    {
        "id": "claude-team",
        "label": "Claude Team 席位",
        "officialRef": "Standard $25(¥168) · Premium $125(¥839)/席（官网2席起）",
        "aipriceSlug": "claude-team",
        "priceaiSlugs": ["claude-team-standard", "claude-team-premium"],
        "hmdSlug": None,
        "note": "Standard 1.25x 不含 Fable 默认额度且市价 ¥411+ 贵于自控过K Pro；6.25x 区分「写明封号/母号赔付」与「高保证金但不保母号被封」",
    },
    {
        "id": "gemini-ultra-20x",
        "label": "Ultra 20x",
        "officialRef": "US$199.99 / 月",
        "aipriceSlug": "gemini-ultra-20x",
        "hmdSlug": "gemini-ultra-20x",
        "note": "含 Antigravity 高配额与 25,000 月度积分（家庭组多为共享，独享 Admin 才完整独立）",
    },
    {
        "id": "gemini-ultra-5x",
        "label": "Ultra 5x",
        "officialRef": "US$99.99 / 月（智利 App Store 约 ¥589）",
        "aipriceSlug": "gemini-ultra-5x",
        "hmdSlug": "gemini-ultra-5x",
        "note": "入门 Ultra 档，家庭组车位约 ¥185–¥288，非家庭组 iOS 正价直充约 ¥615–¥650",
    },
    {
        "id": "gpt-pro-100",
        "label": "GPT Pro 100",
        "officialRef": "US$100 / 月（墨西哥官价约 ¥573）",
        "aipriceSlug": "gpt-pro-100",
        "hmdSlug": "chatgpt-pro-5x",
        "note": "10x Plus 额度，无 5 小时滚窗限制，支持 macOS Skydive（5 小时/周），无 Ultrafast",
    },
    {
        "id": "gpt-pro-200",
        "label": "GPT Pro 200",
        "officialRef": "US$200 / 月（菲区官价约 ¥931）",
        "aipriceSlug": "gpt-pro-200",
        "hmdSlug": "chatgpt-pro-20x",
        "note": "20x Plus 额度，无 5 小时限制，支持 macOS Skydive（10 小时/周）与 GPT-6.2 Sol Ultrafast",
    },
    {
        "id": "gpt-team-5x",
        "label": "GPT Team 5x",
        "officialRef": "官方多席位工作区",
        "aipriceSlug": "gpt-team-5x",
        "hmdSlug": None,
        "note": "有 5 小时限制；避开仅保首登/下午踢人/限网页版禁设备码的 0 刀黑车",
    },
    {
        "id": "gpt-team",
        "label": "GPT Business 1x",
        "officialRef": "US$25 / 席 / 月",
        "aipriceSlug": "gpt-team",
        "hmdSlug": None,
        "note": "12 月 31 日前部分老区带 2x 促销与免费 Fast，1 月 1 日后回落为 1x；无 Skydive",
    },
    {
        "id": "phone-verification",
        "label": "接码",
        "officialRef": "按次或 30 天实卡",
        "aipriceSlug": "phone-verification",
        "hmdSlug": None,
        "note": "避开高危 +1(934)/(567) 屏蔽段，优先选支持自助换号或 30 天实体卡",
    },
    {
        "id": "gpt-free",
        "label": "成品 Free",
        "officialRef": "基础账号",
        "aipriceSlug": "gpt-free",
        "hmdSlug": None,
        "note": "严禁选 iCloud 邮箱成品号（防邮箱被封锁号），优先 Gmail / 微软邮箱 + 2FA",
    },
]

ESCROW_PLATFORMS = {"16688", "链动小铺", "云猫寄售"}

# Strip decorative emojis / symbol variation selectors so display stays crisp and rule-compliant
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0000FE00-\U0000FE0F\U0000200D]+",
    flags=re.UNICODE,
)


def strip_emoji(text: str) -> str:
    return re.sub(r"\s+", " ", EMOJI_RE.sub("", text)).strip()


def normalize_url(url: str) -> str:
    u = url.strip().rstrip("/")
    u = u.replace("http://www.16688.com.cn", "https://www.16688.com.cn")
    u = u.replace("https://16688.com.cn", "https://www.16688.com.cn")
    return u


def fetch_text(url: str, timeout: int = 20) -> str:
    """Fetch UTF-8 HTML from URL with gzip support."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Encoding": "gzip, deflate",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        encoding = (resp.headers.get("Content-Encoding") or "").lower()
        if "gzip" in encoding or raw[:2] == b"\x1f\x8b":
            import gzip

            raw = gzip.decompress(raw)
        return raw.decode("utf-8", errors="replace")


def clean_text(raw: str) -> str:
    """Strip HTML tags, emojis, and collapse whitespace."""
    txt = re.sub(r"<[^>]+>", " ", raw)
    txt = html_lib.unescape(txt)
    return strip_emoji(re.sub(r"\s+", " ", txt).strip())


def extract_warranty_days(title: str, tag_text: str) -> int | None:
    """Infer warranty duration in days from product title and tags."""
    combined = f"{tag_text} {title}"
    if any(k in combined for k in ("质保到账", "保到账")):
        return 0
    if any(k in combined for k in ("无质保", "不质保", "售出不退", "日抛")):
        return 0
    if any(k in combined for k in ("首登", "1小时", "一小时", "2小时", "两小时", "4h", "4H")):
        return 0
    if any(k in combined for k in ("24小时", "24h", "24H", "1天", "质保一天")):
        return 1
    if m := re.search(r"(\d+)\s*天", combined):
        days = int(m.group(1))
        return days if days <= 365 else None
    if any(k in combined for k in ("一个月", "1个月", "质保月", "质保全程", "全程质保", "质保订阅")):
        return 30
    return None


def classify_risk(item: dict[str, Any], category_id: str) -> dict[str, Any]:
    """Classify listing risk level and enumerate exact trigger reasons."""
    title = item["title"]
    tl = title.lower()
    platform = item["platform"]
    delivery = item["delivery"]
    warranty_days = item["warrantyDays"]
    price = item["price"]

    warnings: list[str] = []
    positives: list[str] = []
    score = 0

    if any(k in title for k in ("质保到账", "保到账")):
        warnings.append("仅保到账瞬间，后续掉订阅不赔")
        score -= 40

    if any(k in title for k in ("无质保", "不质保", "封号不质保", "封号不保")) and "质保到账" not in title:
        if "无质保" in title or "不质保" in title:
            warnings.append("无订阅质保或封号不赔")
            score -= 20

    if any(k in tl for k in ("首登", "1小时", "2小时", "4h", "24小时", "24h", "日抛", "2天", "3天", "7天")):
        warnings.append("超短质保/首登易早期掉单")
        score -= 35

    if any(k in title for k in ("仅限网页", "只可用网页", "只能网页", "禁止使用反重力", "禁反重力", "不能用反重力", "Web端")):
        warnings.append("限网页端或禁本地桌面端/反重力")
        score -= 25

    if any(k in tl for k in ("icloud", "ic邮箱", "ic/", "苹果邮箱")):
        warnings.append("含 iCloud 邮箱依赖风险（防邮箱被封锁号）")
        score -= 45

    if any(k in tl for k in ("0元", "0刀", "试用", "bug", "炸", "轮转", "下午", "踢")):
        warnings.append("疑似试用/轮转/随时炸车黑号")
        score -= 45

    if "12.31" in title or "12月31" in title:
        warnings.append("12月31日后双倍促销缩水回 1x")
        score -= 10

    # Claude-specific heuristics for un-audited live rows
    if category_id == "claude-pro":
        if ("免k" in tl or "免kyc" in tl) and "过k" not in tl:
            warnings.append("标「免K」未过 Persona 认证，切IP/重度使用随时可能弹K锁号")
            score -= 22
        if any(k in tl for k in ("过k", "已过k", "已过kyc", "过yc", "已通过")):
            positives.append("标题标明已过 KYC 认证")
            score += 18
        if "ios" in tl and ("直充" in tl or "官方充值" in tl or "官方直充" in tl or "官方卡充" in tl or "充值" in tl):
            warnings.append("11.5后 iOS 充值极易弹 KYC，未过K不到账常不保且多有起购门槛")
            score -= 35
        if "秒封不保" in title or "封号不保" in title:
            warnings.append("封号/秒封不保")
            score -= 10

    if category_id == "claude-team":
        if "母号被封" in title or "被退也不保" in title:
            warnings.append("明确「母号被封/被退也不保」，连坐翻车不赔")
            score -= 30
        if "封号保障" in title or "带质保封号" in title:
            positives.append("标题标明含封号/母号赔付条款（下单需核对保证金与扣费规则）")
            score += 18
        if "包车" in title and "2 席" in title:
            warnings.append("多为单席报价且需2席起发车，点进详情核实总价")
            score -= 15

    if platform in ESCROW_PLATFORMS:
        positives.append(f"{platform} 平台担保收银")
        score += 20
    else:
        warnings.append("自建独立站，无第三方平台担保")
        score -= 15

    if warranty_days is not None and warranty_days >= 28:
        positives.append(f"明示 {warranty_days} 天质保")
        score += 30
    elif warranty_days is None and "质保" in title and "到账" not in title:
        positives.append("标题标明含质保")
        score += 10

    if any(k in title for k in ("正价", "官方充值", "官方卡充", "带账单", "可开票", "非bug", "非 bug")):
        positives.append("标注正价/带账单")
        score += 15

    if any(k in title for k in ("充自己", "自己号", "自己账号", "直充", "CDK", "cdk", "非成品号", "绑定你")):
        positives.append("充入自有账号，免成品号找回风险")
        score += 15
    elif delivery == "车位" or "家庭组" in title:
        positives.append("家庭组/席位模式（用自己邮箱）")
        score += 5

    if category_id == "gpt-free":
        if any(k in tl for k in ("gmail", "谷歌", "gm邮箱", "微软", "outlook")):
            positives.append("非 iCloud 独立邮箱")
            score += 20
        if "2fa" in tl:
            positives.append("附带 2FA")
            score += 10

    if category_id == "phone-verification" and any(k in title for k in ("30天", "实卡", "ATT", "AT&T", "T-Mobile", "自助换号", "100%")):
        positives.append("实卡或支持换号")
        score += 20

    # Price sanity check against extreme bait listings
    if category_id in ("gpt-pro-100", "gemini-ultra-5x") and price < 150:
        warnings.append("远低于正常成本，高度疑似引流/体验号")
        score -= 25

    if score >= 35 and not any(
        k in w for w in warnings for k in ("iCloud", "黑号", "仅保到账", "母号被封", "免K", "弹 KYC")
    ):
        is_sub_cat = category_id in (
            "claude-pro",
            "claude-team",
            "gemini-ultra-20x",
            "gemini-ultra-5x",
            "gpt-pro-100",
            "gpt-pro-200",
            "gpt-team-5x",
            "gpt-team",
        )
        if is_sub_cat and (warranty_days is None or warranty_days < 28 or platform not in ESCROW_PLATFORMS):
            risk_tier = "medium"
            risk_label = "注意限制"
        elif category_id == "claude-team":
            risk_tier = "medium"
            risk_label = "连坐留意"
        else:
            risk_tier = "low"
            risk_label = "低风险优选"
    elif score >= 5 and not any("iCloud" in w or "黑号" in w or "母号被封" in w for w in warnings):
        risk_tier = "medium"
        risk_label = "注意限制"
    else:
        risk_tier = "high"
        risk_label = "高危慎拍"

    return {
        "riskTier": risk_tier,
        "riskLabel": risk_label,
        "riskScore": score,
        "warnings": warnings,
        "positives": positives,
    }


def matches_category(category_id: str, title: str, price: float) -> bool:
    """Filter out cross-category partner ads (e.g. Free/Pro rows inside Ultra tables)."""
    tl = title.lower()
    if category_id == "claude-pro":
        if any(b in tl for b in ("team", "席位", "max", "5x", "20x", "ultra", "6.25")):
            return False
        if any(b in tl for b in ("白号", "普号", "普通账号", "环境配置", "接码", "接马")):
            return False
        return price >= 80
    if category_id == "claude-team":
        return "team" in tl or "席位" in tl or "1.25" in tl or "6.25" in tl or "企业托管" in tl
    if category_id == "gemini-ultra-20x":
        if "ultra" not in tl and "20x" not in tl and "20×" not in tl:
            return False
        if any(bad in tl for bad in ("free号", "pro月卡", "pro 成品", "pro独享")) and "ultra" not in tl:
            return False
        if "5x" in tl and "20x" not in tl and "20×" not in tl:
            return False
        return price >= 80
    if category_id == "gemini-ultra-5x":
        if "ultra" not in tl and "utral" not in tl:
            return False
        if "free号" in tl or ("适合订阅" in tl and "free" in tl):
            return False
        if ("20x" in tl or "20×" in tl) and "5x" not in tl:
            return False
        return price >= 80
    if category_id == "gpt-pro-100":
        if any(b in tl for b in ("pro 200", "pro200", "200$", "200刀", "20x", "pro 500", "pro500", "500$", "500刀", "50x", "25x")):
            if "100" not in tl and "5x" not in tl:
                return False
        return ("pro" in tl or "100" in tl or "5x" in tl) and price >= 150
    if category_id == "gpt-pro-200":
        if any(b in tl for b in ("pro 500", "pro500", "500$", "500刀", "50x", "25x")):
            if "200" not in tl and "20x" not in tl:
                return False
        if "10x" in tl and "20x" not in tl and "20×" not in tl and "200" not in tl:
            return False
        return ("200" in tl or "20x" in tl or "20×" in tl or "pro" in tl) and price >= 250
    if category_id == "gpt-team-5x":
        return "team" in tl or "5x" in tl or "10x" in tl or "车位" in tl
    if category_id == "gpt-team":
        return "team" in tl or "business" in tl or "席位" in tl or "车" in tl
    if category_id == "phone-verification":
        if any(b in tl for b in ("未接", "icloud邮箱", "苹果icloud", "空白邮箱")):
            return False
        return any(k in tl for k in ("接码", "接马", "实卡", "手机", "验证", "att", "t-mobile"))
    if category_id == "gpt-free":
        return "free" in tl or "普号" in tl or "白号" in tl
    return True


def parse_aiprice_category(html_text: str, category_id: str) -> list[dict[str, Any]]:
    """Parse all product rows (including expanded sub-rows) from an aiprice.club category page."""
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    tbody_pattern = re.compile(r"<tbody[^>]*data-cx-channel[^>]*>(.*?)</tbody>", re.S)
    row_pattern = re.compile(r"<tr\b([^>]*)>(.*?)</tr>", re.S)

    for tbody_match in tbody_pattern.finditer(html_text):
        tbody_html = tbody_match.group(1)

        shop_link_m = re.search(
            r'<a[^>]*class="cx-shop-name"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            tbody_html,
            flags=re.S,
        )
        shop_name = clean_text(shop_link_m.group(2)) if shop_link_m else "未知店铺"
        shop_path = shop_link_m.group(1) if shop_link_m else ""
        is_partner = "cx-partner" in tbody_html

        plat_m = re.search(r'<small[^>]*class="cx-platform"[^>]*>(.*?)</small>', tbody_html, flags=re.S)
        plat_raw = clean_text(plat_m.group(1)) if plat_m else ""
        platform = plat_raw.split("/")[0].strip() if "/" in plat_raw else (plat_raw or "自建站")
        store_ref = plat_raw.split("/", 1)[1].strip() if "/" in plat_raw else ""

        chips_m = re.search(r'<span[^>]*class="cx-chips"[^>]*>(.*?)</span>\s*</div>', tbody_html, flags=re.S)
        shop_chips = re.findall(r"<span>(.*?)</span>", chips_m.group(1)) if chips_m else []
        shop_chips = [clean_text(c) for c in shop_chips if clean_text(c)]

        for row_m in row_pattern.finditer(tbody_html):
            row_attrs, row_html = row_m.group(1), row_m.group(2)
            in_stock = 'data-in-stock="1"' in row_attrs or "cx-ok" in row_html
            if not in_stock:
                continue

            outbound_m = re.search(r'data-outbound="(https?://[^"]+)"', row_html)
            href_m = re.search(r'href="(https?://[^"]+)"', row_html)
            buy_url = normalize_url(html_lib.unescape(outbound_m.group(1) if outbound_m else (href_m.group(1) if href_m else "")))
            if not buy_url or buy_url in seen_urls:
                continue

            title_m = re.search(r'data-umami-event-name="([^"]+)"', row_html)
            name_cell_m = re.search(r'<span[^>]*class="cx-name"[^>]*>(.*?)</span>', row_html, flags=re.S)
            term_tags = [clean_text(t) for t in re.findall(r'<em[^>]*class="cx-term[^"]*"[^>]*>(.*?)</em>', row_html)]

            raw_title = strip_emoji(html_lib.unescape(title_m.group(1))) if title_m else clean_text(name_cell_m.group(1) if name_cell_m else "")
            if not raw_title:
                continue

            price_m = re.search(r'<td[^>]*class="cx-price"[^>]*>.*?¥\s*(\d+(?:\.\d+)?)', row_html, flags=re.S)
            if not price_m:
                continue
            price = float(price_m.group(1))
            if price <= 0.05 or not matches_category(category_id, raw_title, price):
                continue

            time_m = re.search(r'<time[^>]*datetime="([^"]+)"[^>]*>(.*?)</time>', row_html, flags=re.S)
            updated_iso = time_m.group(1) if time_m else ""
            updated_rel = clean_text(time_m.group(2)) if time_m else ""

            delivery = "其他"
            for candidate in ("代充", "卡密", "车位", "成品号"):
                if candidate in term_tags:
                    delivery = candidate
                    break

            tag_text = " ".join(term_tags)
            warranty_days = extract_warranty_days(raw_title, tag_text)
            is_family = "家庭组" in raw_title or "拼车" in raw_title or delivery == "车位"

            if platform == "16688" and store_ref:
                store_url = f"https://www.16688.com.cn/shop/{store_ref}"
            elif platform == "链动小铺" and store_ref:
                store_url = f"https://wzyp.cn/shop/{store_ref}"
            else:
                parsed = urllib.parse.urlparse(buy_url)
                store_url = f"{parsed.scheme}://{parsed.netloc}"

            hmd_trace_url = f"https://hmd.ngo/trace?q={urllib.parse.quote(store_url, safe='')}"

            entry: dict[str, Any] = {
                "id": f"{category_id}:{len(items)+1}",
                "title": raw_title,
                "price": price,
                "shopName": shop_name,
                "shopUrl": store_url,
                "aipriceShopUrl": f"https://aiprice.club{shop_path}" if shop_path else "",
                "hmdTraceUrl": hmd_trace_url,
                "platform": platform,
                "isPartner": is_partner,
                "shopMeta": shop_chips,
                "delivery": delivery,
                "isFamily": is_family,
                "tags": term_tags,
                "warrantyDays": warranty_days,
                "updatedAt": updated_iso,
                "updatedRel": updated_rel,
                "buyUrl": buy_url,
            }
            entry.update(classify_risk(entry, category_id))
            items.append(entry)
            seen_urls.add(buy_url)

    items.sort(key=lambda x: (x.get("checkoutPrice") or x["price"], -x["riskScore"]))
    return items


def parse_priceai_claude_team(slug: str) -> list[dict[str, Any]]:
    """Fetch secondary live quotes from priceai.cc for Claude Team Standard/Premium."""
    url = f"https://priceai.cc/products/{slug}"
    html_text = fetch_text(url)
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html_text, re.S)
    decoded: list[str] = []
    for c in chunks:
        try:
            decoded.append(json.loads('"' + c + '"'))
        except Exception:
            pass
    joined = "\n".join(decoded)

    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for m in re.finditer(r'\{[^{}]*"sourceTitle":', joined):
        s = m.start()
        depth, in_str, esc, end = 0, False, False, s
        for i in range(s, min(len(joined), s + 8000)):
            ch = joined[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        end = i + 1
                        break
        try:
            obj = json.loads(joined[s:end])
        except Exception:
            continue
        if obj.get("status") != "in_stock":
            continue
        buy_url = normalize_url(obj.get("url") or "")
        if not buy_url or buy_url in seen:
            continue
        seen.add(buy_url)
        price = float(obj.get("price") or 0)
        if price <= 10:
            continue
        title = strip_emoji(str(obj.get("sourceTitle") or ""))
        shop_name = strip_emoji(str(obj.get("sourceStoreName") or obj.get("sourceName") or "未知店铺"))
        shop_url = normalize_url(str(obj.get("shopUrl") or ""))
        if "16688" in buy_url:
            platform = "16688"
        elif "wzyp.cn" in buy_url:
            platform = "链动小铺"
        elif "catfk.com" in buy_url:
            platform = "云猫寄售"
        else:
            platform = "自建站"
        ftags = obj.get("filterTags") or []
        delivery = "成品号" if "delivery_account" in ftags else ("代充" if "delivery_recharge" in ftags else "车位")
        warranty_days = extract_warranty_days(title, " ".join(ftags))
        hmd_trace_url = f"https://hmd.ngo/trace?q={urllib.parse.quote(shop_url or buy_url, safe='')}"
        entry: dict[str, Any] = {
            "id": f"claude-team:pa:{len(results)+1}",
            "title": title,
            "price": price,
            "shopName": shop_name,
            "shopUrl": shop_url,
            "aipriceShopUrl": "",
            "hmdTraceUrl": hmd_trace_url,
            "platform": platform,
            "isPartner": False,
            "shopMeta": [s for s in [obj.get("platformSalesText")] if s],
            "delivery": delivery,
            "isFamily": True,
            "tags": [],
            "warrantyDays": warranty_days,
            "updatedAt": str(obj.get("capturedAt") or ""),
            "updatedRel": "PriceAI同步",
            "buyUrl": buy_url,
        }
        entry.update(classify_risk(entry, "claude-team"))
        results.append(entry)
    return results


def merge_audited_claude(
    category_id: str,
    items: list[dict[str, Any]],
    audited_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    """Remove dead/closed links, apply audited checkout/KYC/deposit overrides, and append audited items."""
    excluded = {normalize_url(u) for u in audited_cfg.get("excludeUrls", [])}
    overrides = {normalize_url(k): v for k, v in audited_cfg.get("overridesByUrl", {}).items()}

    filtered: list[dict[str, Any]] = []
    seen: set[str] = set()
    for it in items:
        u = normalize_url(it["buyUrl"])
        if u in excluded or u in seen:
            continue
        seen.add(u)
        if u in overrides:
            it = {**it, **overrides[u]}
        filtered.append(it)

    extras = audited_cfg.get("extraItems", {}).get(category_id, [])
    for idx, raw_ex in enumerate(extras, 1):
        u = normalize_url(raw_ex["buyUrl"])
        if u in excluded:
            continue
        shop_url = raw_ex.get("shopUrl") or u
        hmd_trace = f"https://hmd.ngo/trace?q={urllib.parse.quote(shop_url, safe='')}"
        merged_extra = {
            "id": f"{category_id}:audited:{idx}",
            "shopUrl": shop_url,
            "aipriceShopUrl": "",
            "hmdTraceUrl": hmd_trace,
            "isPartner": False,
            "isFamily": category_id == "claude-team" or raw_ex.get("delivery") == "车位",
            "tags": [],
            "updatedAt": audited_cfg.get("auditDate", ""),
            "updatedRel": f"实测 {audited_cfg.get('auditDate', '')}",
            **raw_ex,
        }
        if u in seen:
            # Upgrade existing row in-place with audited extra fields
            for i, prev in enumerate(filtered):
                if normalize_url(prev["buyUrl"]) == u:
                    filtered[i] = {**prev, **merged_extra, "updatedRel": prev.get("updatedRel") or merged_extra["updatedRel"]}
                    break
        else:
            seen.add(u)
            filtered.append(merged_extra)

    # Guarantee all audited items survive truncation alongside lowest-priced live items
    audited_list = [it for it in filtered if it.get("audited")]
    live_only = [it for it in filtered if not it.get("audited")]
    merged = audited_list + live_only[: max(0, 260 - len(audited_list))]
    merged.sort(key=lambda x: (x.get("checkoutPrice") or x["price"], -x.get("riskScore", 0)))
    return merged


def extract_hmd_stats(html_text: str) -> dict[str, Any]:
    """Extract summary median/lowest/count metadata from hmd.ngo category page."""
    txt = clean_text(re.sub(r"<script.*?</script>|<style.*?</style>", " ", html_text, flags=re.S))
    low_m = re.search(r"有货的最低价\s*¥\s*(\d+(?:\.\d+)?)", txt)
    shops_m = re.search(r"在售卡网\s*(\d+)\s*家", txt)
    quotes_m = re.search(r"(\d+)\s*条报价", txt)
    return {
        "hmdLowest": float(low_m.group(1)) if low_m else None,
        "hmdShops": int(shops_m.group(1)) if shops_m else None,
        "hmdQuotes": int(quotes_m.group(1)) if quotes_m else None,
    }


def load_audited_config(root: Path) -> dict[str, Any]:
    cfg_path = root / "data" / "claude_audited.json"
    if cfg_path.exists():
        return json.loads(cfg_path.read_text(encoding="utf-8"))
    return {}


def sync_all(output_path: Path, audited_cfg: dict[str, Any]) -> dict[str, Any]:
    """Fetch all configured categories and write structured catalog JSON."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    categories_out: list[dict[str, Any]] = []

    for cat in CATEGORIES:
        ap_url = f"https://aiprice.club/market/category/{cat['aipriceSlug']}"
        print(f"Fetching {cat['id']} from {ap_url} ...", flush=True)
        try:
            ap_html = fetch_text(ap_url)
            items = parse_aiprice_category(ap_html, cat["id"])
        except Exception as exc:
            print(f"  WARN failed fetching {ap_url}: {exc}", file=sys.stderr)
            items = []

        for p_slug in cat.get("priceaiSlugs", []):
            try:
                p_items = parse_priceai_claude_team(p_slug)
                existing = {normalize_url(x["buyUrl"]) for x in items}
                for pi in p_items:
                    if normalize_url(pi["buyUrl"]) not in existing:
                        items.append(pi)
                        existing.add(normalize_url(pi["buyUrl"]))
            except Exception as exc:
                print(f"  WARN failed fetching priceai {p_slug}: {exc}", file=sys.stderr)

        if cat["id"] in ("claude-pro", "claude-team"):
            items = merge_audited_claude(cat["id"], items, audited_cfg)

        hmd_stats: dict[str, Any] = {}
        if cat.get("hmdSlug"):
            hmd_url = f"https://hmd.ngo/p/{cat['hmdSlug']}"
            try:
                hmd_html = fetch_text(hmd_url)
                hmd_stats = extract_hmd_stats(hmd_html)
            except Exception as exc:
                print(f"  WARN failed fetching {hmd_url}: {exc}", file=sys.stderr)

        low_risk_items = [it for it in items if it["riskTier"] == "low"]
        audited_items = [it for it in items if it.get("audited")]
        eff_prices = [it.get("checkoutPrice") or it["price"] for it in items]
        median_price = sorted(eff_prices)[len(eff_prices) // 2] if eff_prices else None

        cat_payload: dict[str, Any] = {
            "id": cat["id"],
            "label": cat["label"],
            "officialRef": cat["officialRef"],
            "note": cat["note"],
            "sourceUrl": ap_url,
            "hmdUrl": f"https://hmd.ngo/p/{cat['hmdSlug']}" if cat.get("hmdSlug") else "https://hmd.ngo/check",
            "totalInStock": len(items),
            "lowRiskCount": len(low_risk_items),
            "auditedCount": len(audited_items),
            "lowestPrice": eff_prices[0] if eff_prices else None,
            "lowestLowRiskPrice": (
                min(it.get("checkoutPrice") or it["price"] for it in low_risk_items)
                if low_risk_items
                else None
            ),
            "medianPrice": median_price,
            **hmd_stats,
            "items": items[:260],
        }
        guide = audited_cfg.get("guides", {}).get(cat["id"])
        if guide:
            cat_payload["guide"] = guide

        categories_out.append(cat_payload)
        print(
            f"  -> {len(items)} in-stock items ({len(low_risk_items)} low-risk, {len(audited_items)} audited), "
            f"lowest=¥{eff_prices[0] if eff_prices else 'N/A'}"
        )

    payload = {
        "generatedAt": now_iso,
        "auditDate": audited_cfg.get("auditDate"),
        "hmdSummary": audited_cfg.get("hmdSummary"),
        "sources": ["aiprice.club", "priceai.cc", "hmd.ngo", "人工逐页实测台账"],
        "categories": categories_out,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return payload


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    out = root / "public" / "data" / "catalog.json"
    audited_cfg = load_audited_config(root)
    payload = sync_all(out, audited_cfg)
    total = sum(c["totalInStock"] for c in payload["categories"])
    if total == 0:
        print("ERROR: zero items synced across all categories", file=sys.stderr)
        return 1
    print(f"Sync complete: {total} total listings written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
