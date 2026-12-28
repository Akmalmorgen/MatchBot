import re
from typing import Dict, Any, List, Optional, Tuple
import config
from db import pool, is_user_vip


def extract_interest_tokens(text: Optional[str]) -> List[str]:
    if not text:
        return []
    tokens = re.findall(r"[\w]{3,}", text.lower())
    return list(set(tokens))[:30]


def age_bracket_sql(age: int) -> Tuple[str, str]:
    """
    Returns (hard_age_filter_sql, age_priority_case_sql)
    Strict isolation between 12-17 and 18-35.
    """
    if 12 <= age <= 15:
        return "u.age BETWEEN 12 AND 16", f"CASE WHEN u.age = {age} THEN 1 ELSE 2 END"
    if 16 <= age <= 17:
        return "u.age BETWEEN 16 AND 18", f"CASE WHEN u.age = {age} THEN 1 ELSE 2 END"
    if age == 18:
        return "u.age BETWEEN 18 AND 22", "CASE WHEN u.age BETWEEN 18 AND 20 THEN 1 ELSE 2 END"
    # 19..35 strictly >= 18
    min_a = max(18, age - 2)
    max_a = min(35, age + 2)
    return (
        f"u.age BETWEEN {min_a} AND {max_a}",
        f"CASE WHEN u.age = {age} THEN 1 WHEN ABS(u.age - {age}) = 1 THEN 2 ELSE 3 END",
    )


async def find_next_candidate(viewer: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    viewer_id = viewer["user_id"]
    viewer_age = int(viewer.get("age") or 18)
    viewer_lang = viewer.get("lang") or "ru"
    viewer_country = viewer.get("country_code") or config.LANG_TO_COUNTRY.get(viewer_lang, "RU")
    viewer_city = (viewer.get("city") or "").strip()
    target_gender = viewer.get("target_gender") or "all"
    has_geo = bool(viewer.get("has_geo"))
    vip = is_user_vip(viewer)

    hard_age_sql, age_prio_sql = age_bracket_sql(viewer_age)

    conditions = [
        "u.user_id != $1",
        "u.is_active = TRUE",
        "u.is_paused = FALSE",
        "u.reg_step = 'completed'",
        "u.is_perm_banned = FALSE",
        "(u.banned_until IS NULL OR u.banned_until < NOW())",
        "u.photo_file_id IS NOT NULL",
        hard_age_sql,
    ]
    params: List[Any] = [viewer_id]
    p_idx = 2

    if target_gender in ("male", "female"):
        conditions.append(f"u.gender = ${p_idx}")
        params.append(target_gender)
        p_idx += 1

    # Free user language restriction; VIP bypasses language barrier
    if not vip:
        if viewer_lang == "ru":
            conditions.append("u.lang = 'ru'")
        elif viewer_lang == "uz":
            conditions.append("u.lang IN ('uz', 'ru')")
        else:
            conditions.append(f"u.lang = ${p_idx}")
            params.append(viewer_lang)
            p_idx += 1

    # VIP manual 6-country filter
    search_country = viewer.get("search_country") or "auto"
    if vip and search_country in config.COUNTRY_TO_LANG:
        conditions.append(f"u.country_code = ${p_idx}")
        params.append(search_country)
        p_idx += 1

    # Geo-cascade tier expression (used for Free and VIP 'auto')
    if has_geo and viewer_city:
        capitals = config.COUNTRY_CAPITALS.get(viewer_country, ())
        cap_placeholders = []
        for cap in capitals:
            cap_placeholders.append(f"LOWER(${p_idx})")
            params.append(cap)
            p_idx += 1
        neighbors = config.NEIGHBOR_COUNTRIES.get(viewer_country, [])
        neighbor_case_parts = []
        for n_rank, n_code in enumerate(neighbors, start=4):
            neighbor_case_parts.append(f"WHEN u.country_code = '{n_code}' THEN {n_rank}")
        cap_sql = f"LOWER(COALESCE(u.city, '')) IN ({', '.join(cap_placeholders)})" if cap_placeholders else "FALSE"
        city_param_idx = p_idx
        params.append(viewer_city)
        p_idx += 1
        country_param_idx = p_idx
        params.append(viewer_country)
        p_idx += 1
        geo_tier_sql = f"""
            CASE
                WHEN u.country_code = ${country_param_idx} AND LOWER(COALESCE(u.city, '')) = LOWER(${city_param_idx}) THEN 1
                WHEN u.country_code = ${country_param_idx} AND ({cap_sql}) THEN 2
                WHEN u.country_code = ${country_param_idx} THEN 3
                {' '.join(neighbor_case_parts)}
                ELSE 9
            END
        """
    else:
        geo_tier_sql = "1"

    # VIP interest overlap score
    if vip:
        tokens = extract_interest_tokens(f"{viewer.get('interests', '')} {viewer.get('bio', '')}")
        if tokens:
            like_parts = []
            for tok in tokens[:10]:
                like_parts.append(f"(CASE WHEN LOWER(COALESCE(u.interests, '') || ' ' || COALESCE(u.bio, '')) LIKE ${p_idx} THEN 1 ELSE 0 END)")
                params.append(f"%{tok}%")
                p_idx += 1
            interest_score_sql = f"({' + '.join(like_parts)})"
        else:
            interest_score_sql = "0"
    else:
        interest_score_sql = "0"

    candidate_vip_sql = "CASE WHEN u.is_lifetime_vip = TRUE OR u.vip_until > NOW() THEN 1 ELSE 0 END"
    unseen_sql = "CASE WHEN lv.id IS NULL THEN 0 ELSE 1 END"

    if vip:
        order_by = f"""
            {unseen_sql} ASC,
            {candidate_vip_sql} DESC,
            {interest_score_sql} DESC,
            {geo_tier_sql} ASC,
            {age_prio_sql} ASC,
            u.last_active_at DESC,
            lv.viewed_at ASC NULLS FIRST
        """
    else:
        order_by = f"""
            {unseen_sql} ASC,
            {geo_tier_sql} ASC,
            {age_prio_sql} ASC,
            {candidate_vip_sql} DESC,
            u.last_active_at DESC,
            lv.viewed_at ASC NULLS FIRST
        """

    where_clause = " AND ".join(conditions)
    query = f"""
        SELECT u.*, lv.viewed_at AS prev_viewed_at
        FROM users u
        LEFT JOIN likes_views lv
               ON lv.viewer_id = $1 AND lv.target_id = u.user_id
        WHERE {where_clause}
        ORDER BY {order_by}
        LIMIT 1
    """
    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, *params)
        return dict(row) if row else None
