// Stable questionnaire ids and ordering. These are an API contract with
// donations/review_questions.py; translated labels are joined in copy/review.
export const REVIEW_QUESTION_IDS = {
  common: ["macedonian", "contains_nsfw"],
  audio: ["matches_text", "good_quality"],
  handwritten: ["matches_source", "legible"],
  raw_text: ["legible", "genuine"],
};

export const INFORMATIONAL_REVIEW_QUESTION_IDS = {
  raw_text: ["contains_personal_data"],
};
