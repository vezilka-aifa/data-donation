// Field requirement lists shown under password / username inputs across the auth
// surfaces (register, change/set password, change/set username, reset). These
// MIRROR the backend validators in authorization/validators.py - keep them in
// sync if the backend rules change. Standard Macedonian, strings only.

export const passwordRules = [
  "Лозинката смее да содржи најмалку 8 карактери",
  "Не смее да биде составена само од бројки",
  "Не треба да биде премногу слична на твоите лични податоци",
];

export const usernameRules = [
  "Псевдонимот треба да биде помеѓу 3 и 48 карактери",
  "Дозволени се букви, бројки, точка (.), долна црта(_) и црта(-)",
  "Не е дозволено користење на празно место",
  "Не започнува или завршува со точка, долна црта или црта",
];
