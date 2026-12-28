@router.message(F.text.in_({"🏠 Меню", "⬅️ Назад", "❌ Отмена"}))
async def staff_back_or_cancel(message: Message, state: FSMContext) -> None:
    user = await db.get_user(message.from_user.id)
    if not user:
        return
    cur = await state.get_state() or ""

    # Не перехватываем пользовательские состояния (лента и редактирование профиля)
    if cur.startswith("FeedFSM:"):
        from handlers.user import show_next_feed_card
        await state.set_state(None)
        return await show_next_feed_card(message, state, user)

    if cur.startswith("EditProfileFSM:"):
        from handlers.user import open_my_profile
        await state.clear()
        return await open_my_profile(message)

    await state.clear()
    if message.text == "🏠 Меню":
        await message.answer(
            "🏠 Главное меню:",
            reply_markup=kb.main_menu_kb(user["lang"], user["user_id"], user["role"]),
        )
    elif is_staff(user) and (cur.startswith("AdminModFSM:") or message.text == "⬅️ Назад"):
        await message.answer("Панель управления:", reply_markup=staff_menu_kb(user["user_id"]))
    else:
        await message.answer(
            "🏠 Главное меню:",
            reply_markup=kb.main_menu_kb(user["lang"], user["user_id"], user["role"]),
        )
