// Municipalities of North Macedonia for the residence (Општина) dropdown.
// Mirrors authorization/municipalities.py on the backend - keep them in sync.
// Stored value === the Cyrillic name, OUTSIDE_MK for users abroad, "" if unset.

export const OUTSIDE_MK = "outside_mk";

// The 80 municipalities (incl. the 10 Skopje ones) + „Град Скопје", alphabetical.
const MUNICIPALITY_NAMES = [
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
  "Град Скопје",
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
];

// `Dropdown` options: outside pinned at the top, then the municipalities.
export function getMunicipalityOptions(municipalityCopy) {
  return [
    { value: OUTSIDE_MK, label: municipalityCopy.outsideMacedonia },
    ...MUNICIPALITY_NAMES.map((name) => ({ value: name, label: name, lang: "mk" })),
  ];
}

// Stored value → display label (null when unset, so callers can show a placeholder).
export function municipalityLabel(value, municipalityCopy) {
  if (!value) return null;
  if (value === OUTSIDE_MK) return municipalityCopy.outsideMacedonia;
  return value;
}
