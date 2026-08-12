"""Canonical municipalities of North Macedonia for the user `municipality`
field.

The FE mirrors this set in vezilka-fe/lib/municipalities.js - keep them in
sync. A value the FE offers that is missing here would 400 on save.

Stored value === the Cyrillic name, OR the `OUTSIDE` sentinel for users abroad,
OR "" when unset.
"""

from rest_framework import serializers

# Sentinel for „Живеам надвор од Македонија" (the label lives on the FE).
OUTSIDE = "outside_mk"

# The 80 municipalities (alphabetical, Cyrillic) - already includes the 10
# Skopje municipalities (Центар, Карпош, Аеродром, …).
MUNICIPALITIES = [
    "Аеродром",
    "Арачиново",
    "Берово",
    "Битола",
    "Богданци",
    "Боговиње",
    "Босилово",
    "Брвеница",
    "Бутел",
    "Валандово",
    "Василево",
    "Вевчани",
    "Велес",
    "Виница",
    "Врапчиште",
    "Гази Баба",
    "Гевгелија",
    "Ѓорче Петров",
    "Гостивар",
    "Градско",
    "Дебар",
    "Дебарца",
    "Делчево",
    "Демир Капија",
    "Демир Хисар",
    "Дојране",
    "Долнени",
    "Желино",
    "Зелениково",
    "Зрновци",
    "Илинден",
    "Јегуновце",
    "Кавадарци",
    "Карбинци",
    "Карпош",
    "Кисела Вода",
    "Кичево",
    "Конче",
    "Кочани",
    "Кратово",
    "Крива Паланка",
    "Кривогаштани",
    "Крушево",
    "Куманово",
    "Липково",
    "Лозово",
    "Маврово и Ростуша",
    "Македонска Каменица",
    "Македонски Брод",
    "Могила",
    "Неготино",
    "Новаци",
    "Ново Село",
    "Охрид",
    "Петровец",
    "Пехчево",
    "Пласница",
    "Прилеп",
    "Пробиштип",
    "Радовиш",
    "Ранковце",
    "Ресен",
    "Росоман",
    "Сарај",
    "Свети Николе",
    "Сопиште",
    "Старо Нагоричане",
    "Струга",
    "Струмица",
    "Студеничани",
    "Теарце",
    "Тетово",
    "Центар",
    "Центар Жупа",
    "Чаир",
    "Чашка",
    "Чешиново",
    "Чучер Сандево",
    "Штип",
    "Шуто Оризари",
]

# „Град Скопје" - the City of Skopje special unit, offered as a convenience
# entry alongside its 10 constituent municipalities.
SELECTABLE = MUNICIPALITIES + ["Град Скопје"]

VALID_MUNICIPALITY_VALUES = set(SELECTABLE) | {OUTSIDE}


def validate_municipality(value):
    """Allow empty (unset); otherwise the value must be a known municipality
    or the OUTSIDE sentinel. Raises a DRF ValidationError otherwise."""
    if value in ("", None):
        return value
    if value not in VALID_MUNICIPALITY_VALUES:
        raise serializers.ValidationError("Непозната општина.")
    return value
