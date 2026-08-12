// Copy for the post-signup onboarding step (/complete-signup): municipality +
// group/organization join. Strings only, server-safe (no "use client").

export const onboardingCopy = {
  title: "Завршете го профилот",
  intro:
    "Дополнете ги овие податоци за да ви помогнеме подобро да придонесете. Сите полиња се изборни.",

  emailHeading: "Е-пошта",
  emailNote:
    "Додадете е-пошта за да можете да ја вратите сметката и да добивате известувања.",

  municipalityHeading: "Општина",
  municipalityPlaceholder: "Изберете општина",

  groupsHeading: "Групи",
  organizationsHeading: "Организации",
  searchPlaceholder: "Пребарај или создај…",
  createOption: (name) => `Создај „${name}“`,
  membersCount: (n) => `${n} членови`,
  joinedHeading: "Зачленети:",

  finish: "Заврши",
  skip: "Прескокни за подоцна",
  saving: "Се зачувува…",
};
