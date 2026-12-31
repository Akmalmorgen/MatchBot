from typing import Any, Dict, Optional

import db


async def find_next_candidate(viewer: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    viewer_id = viewer["user_id"]
    viewer_age = db.rec_get(viewer, "age") or 18
    min_age, max_age = (12, 17) if viewer_age <= 17 else (18, 35)
    viewer_gender = str(db.rec_get(viewer, "gender") or "M").strip().upper()
    if viewer_gender in ("MALE", "M", "BOY", "MAN"):
        viewer_gender = "M"
    elif viewer_gender in ("FEMALE", "F", "GIRL", "WOMAN"):
        viewer_gender = "F"
    target_gender = str(db.rec_get(viewer, "target_gender") or "ALL").strip().upper()
    if target_gender in ("MALE", "M", "BOY", "MAN"):
        target_gender = "M"
    elif target_gender in ("FEMALE", "F", "GIRL", "WOMAN"):
        target_gender = "F"
    elif target_gender in ("ALL", "ANY"):
        target_gender = "ALL"
    vip = db.is_vip_record(viewer)

    conditions = [
        "u.user_id != $1",
        "u.reg_step = 'completed'",
        "u.is_active = TRUE",
        "u.is_banned = FALSE",
        "u.age BETWEEN $2 AND $3",
        "(u.target_gender = 'ALL' OR u.target_gender = $4)",
        "u.photo_id IS NOT NULL",
        "NOT EXISTS (SELECT 1 FROM likes_views lv WHERE lv.viewer_id = $1 AND lv.target_id = u.user_id)",
    ]
    params = [viewer_id, min_age, max_age, viewer_gender]

    if target_gender in ("M", "F"):
        params.append(target_gender)
        conditions.append(f"u.gender = ${len(params)}")

    vip_filter_country = db.rec_get(viewer, "vip_filter_country")
    country_code = db.rec_get(viewer, "country_code")
    if vip and vip_filter_country and vip_filter_country != "ALL":
        params.append(vip_filter_country)
        conditions.append(f"u.country_code = ${len(params)}")
    elif not vip and country_code:
        params.append(country_code)
        conditions.append(f"(u.country_code = ${len(params)} OR u.country_code IS NULL)")

    city = db.rec_get(viewer, "city") or ""
    params.append(city)
    city_index = len(params)

    geo_order = ""
    latitude = db.rec_get(viewer, "geo_lat")
    longitude = db.rec_get(viewer, "geo_lon")
    if latitude is not None and longitude is not None:
        params.extend([latitude, longitude])
        latitude_index, longitude_index = len(params) - 1, len(params)
        geo_order = f"""
            CASE WHEN u.geo_lat IS NOT NULL AND u.geo_lon IS NOT NULL THEN 0 ELSE 1 END,
            POWER(u.geo_lat - ${latitude_index}, 2)
                + POWER((u.geo_lon - ${longitude_index}) * COS(RADIANS(${latitude_index})), 2),
        """

    query = f"""
        SELECT u.*
        FROM users u
        WHERE {" AND ".join(conditions)}
        ORDER BY
            CASE WHEN EXISTS (
                SELECT 1
                FROM likes_views incoming
                WHERE incoming.viewer_id = u.user_id
                  AND incoming.target_id = $1
                  AND incoming.action IN ('like', 'superlike', 'matched')
                  AND incoming.is_seen_by_target = FALSE
                  AND incoming.viewed_at > NOW() - INTERVAL '3 hours'
            ) THEN 0 ELSE 1 END,
            {geo_order}
            CASE WHEN LOWER(COALESCE(u.city, '')) = LOWER(${city_index}) AND ${city_index} != '' THEN 0 ELSE 1 END,
            CASE WHEN u.is_lifetime_vip = TRUE OR u.vip_until > NOW() THEN 0 ELSE 1 END,
            u.last_active_at DESC
        LIMIT 1
    """
    return await db.pool.fetchrow(query, *params)
