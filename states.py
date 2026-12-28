from aiogram.fsm.state import State, StatesGroup


class RegState(StatesGroup):
    lang = State()
    rules = State()
    name = State()
    age = State()
    gender = State()
    target_gender = State()
    photo = State()
    verify_video = State()
    bio = State()
    interests = State()
    geo = State()
    check_username = State()


class ProfileEditState(StatesGroup):
    name = State()
    age = State()
    gender = State()
    target_gender = State()
    bio = State()
    interests = State()
    photo = State()
    geo = State()
    verify_video = State()
    vip_country = State()


class FeedState(StatesGroup):
    superlike = State()
    report_reason = State()


class AdminModState(StatesGroup):
    verify_ban_duration = State()
    report_ban_duration = State()
    ban_target = State()
    ban_duration = State()
    ban_reason = State()
    unban_target = State()
    inspect_target = State()
    mod_add_target = State()
    mod_remove_target = State()
    vip_grant_target = State()
    vip_grant_days = State()
    ref_reset_target = State()
    payment_lookup = State()
    payment_refund_id = State()
    broadcast_audience = State()
    broadcast_content = State()
