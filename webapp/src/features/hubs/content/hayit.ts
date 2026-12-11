/**
 * Hayit — Ramazon hayiti and Qurbon hayiti on one page (KEYWORD_RESEARCH_2026-12 §4 W4):
 * `hayit tabrigi` and `hayit muborak` are G#1 + YT#1 and no hub served them. uz-Latn first;
 * `/uz-cyrl/hayit` later. The occasion is the generic `holiday`, so the hub seeds the note with
 * the day's name ("Hayit."), as the New Year hub does.
 *
 * **No date, anywhere.** Ramazon hayiti 2027 is only provisional until the Muslim Board of
 * Uzbekistan announces it (§4 W4), and both Hayits move every year, so the copy says who
 * announces the date and never prints one — not a day, not a month, not a year. A test holds
 * that.
 *
 * Searches build through Ramadan, so the Ramadan greeting section (`ramazon tabrigi`, `ramazon
 * muborak`, not measured, §2.1) opens the page (§4 W4, §4 "—" row). The page owns `hayit
 * tabrigi onamga` (§6.2 "Hayit vs Onamga"): /onamga links here from a `Hayitda` item. Never
 * the bare `hayit` (Haiti, hayit namozi, §6.1) — always with `tabrigi` / `muborak` / `qoʻshiq`.
 *
 * **What the song can promise.** The lyric and moderation rules reject religious material
 * (pipeline.prompts `_SHARED_RULES` rule 3 and the moderation prompt), so the page sells a
 * family greeting — the dasturxon, the visits, the wishes — and says plainly that prayers and
 * religious text are not written into the song. Whether a note that says "Hayit" passes
 * moderation has NOT been tested (a test lyric write is a paid call): check one before this
 * page is deployed. "Ramazon bayrami" is not used: the brand rule bans the bare common noun
 * next to the Bayram brand (bc681be).
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const HAYIT: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Hayit tabrigi",
    teaser: "Ramazon va Qurbon hayitiga ismi kuylangan tabrik",
    title: "Hayit tabrigi — yaqiningiz ismi bilan qoʻshiq · Bayram",
    description:
      "Hayit tabrigi va Ramazon tabriklari: onangiz, opangiz yoki akangiz ismi kuylangan qoʻshiq — Ramazon va Qurbon hayitiga. Matn bepul, yozib olish {price} soʻm.",
    serviceName: "Hayit tabrigi qoʻshigʻi ismi bilan",
    eyebrow: "Hayit sovgʻasi",
    h1: "Hayit tabrigi — yaqiningiz ismi kuylangan qoʻshiq",
    noteSeed: "Hayit.",
    lead: "Hayit kuni hamma bir-biriga «Hayitingiz muborak» deydi. Siz buni qoʻshiq qilib ayting.",
    intro: [
      "Hayit — oila yigʻiladigan kun: dasturxon yoziladi, qarindoshlar bir-birinikiga boradi, bolalar hayitlik yigʻadi. Uzoqdagilar esa telefon orqali tabriklaydi — koʻpincha guruhdan guruhga aylanib yurgan bir xil rasm va matnlar bilan. Bu yil boshqacha tabriklang: yaqiningizning ismi kuylangan qoʻshiq bilan.",
      "Siz ism va u haqda bir-ikki ogʻiz gap yozasiz: oilangizda qanday odatlar bor, Hayit dasturxoniga kim nima pishiradi, unga nima tilaysiz. Qoʻshiq matni shu gaplardan yoziladi va ekranga chiqadi; uni yozib olishdan oldin bepul oʻqiysiz.",
      "Hayit sanasini har yili Oʻzbekiston musulmonlari idorasi eʼlon qiladi. Qoʻshiqni oldindan tayyorlab qoʻysangiz, u «Qoʻshiqlarim» boʻlimida saqlanadi — Hayit kuni faqat yuborish qoladi.",
    ],
    sections: [
      {
        heading: "Ramazon tabriklari: Ramazon oyi muborak boʻlsin",
        paragraphs: [
          "Ramazon oyida yaqinlarga tabrik yuborish odat boʻlgan. Quyidagi soʻzlardan birini oling yoki oʻzingiznikini yozing. Oy oxiriga borib Hayit qoʻshigʻini ham tayyorlab qoʻying.",
        ],
        items: [
          {
            title: "Ota-onaga",
            body: "«Ramazon oyi muborak boʻlsin, onajon! Dasturxoningiz doim toʻkin boʻlsin.» «Dadajon, bu oy sizga sogʻlik va xotirjamlik olib kelsin.»",
          },
          {
            title: "Opa-singil va aka-ukaga",
            body: "«Opajon, Ramazon muborak! Iftorlik dasturxoningiz yaqinlar bilan gavjum boʻlsin.» «Akajonim, oilangizga tinchlik va baraka tilayman.»",
          },
          {
            title: "Doʻst va dugonaga",
            body: "«Dugonajon, Ramazon muborak! Bu oy senga xotirjamlik va quvonch olib kelsin.»",
          },
        ],
      },
      {
        heading: "Ramazon hayiti va Qurbon hayiti",
        paragraphs: [
          "Yilda ikki Hayit nishonlanadi: Ramazon oyi tugagach — Ramazon hayiti, undan ikki oydan koʻproq vaqt oʻtib — Qurbon hayiti. Ikkalasining sanasi har yili oʻzgaradi. Qoʻshiq ikkalasiga ham mos: izohga qaysi Hayit ekanini yozing — «Ramazon hayiti» yoki «Qurbon hayiti».",
        ],
      },
      {
        heading: "Hayit tabrigi kimga",
        items: [
          {
            title: "Onamga",
            body: "«Onajon, Hayitingiz muborak!» Hayit dasturxonini yozgan, hammani bir joyga yigʻgan onangizga rahmat aytadigan qoʻshiq.",
            link: "mum",
          },
          {
            title: "Opalarimga",
            body: "«Opajon, Hayitingiz muborak boʻlsin!» Bolalikdagi Hayitlar, birga pishirgan somsa va chak-chaklar haqida.",
          },
          {
            title: "Akajonimga",
            body: "«Akajonim, Hayit muborak!» Uzoqda ishlayotgan akangizga — uyni, oilani va qaytishini kutayotganingizni eslatadigan qoʻshiq.",
          },
          {
            title: "Dugonamga",
            body: "«Dugonajon, Hayiting muborak!» Ichki hazillar va birga oʻtkazgan Hayitlar haqida quvnoq qoʻshiq.",
          },
        ],
      },
      {
        heading: "Qoʻshiqda nima boʻladi",
        paragraphs: [
          "Hayit qoʻshigʻi — oilaviy tabrik: dasturxon, mehmondorchilik, yaqinlar diydori va sizning tilaklaringiz. Duo va diniy matnlar qoʻshiqqa yozilmaydi — ularni oʻzingiz ayting, qoʻshiq esa oilangiz haqida boʻlsin.",
        ],
      },
    ],
    how: [
      {
        title: "Ism va izoh",
        body: "Kimga atalganini yozing. Izohdagi «Hayit» soʻzini qoldirib, qaysi Hayit ekanini qoʻshing.",
      },
      {
        title: "Uslub va ovoz",
        body: "Oʻn xil uslubdan birini va ayol, erkak yoki duet ovozini tanlaysiz.",
      },
      {
        title: "Soʻzlarni oʻqing, keyin yozib olamiz",
        body: "Matnni bepul koʻrasiz. Toʻlovdan soʻng qoʻshiq yozib olinadi va Telegramga ham keladi.",
      },
    ],
    genresLine:
      "Hayitga Oʻzbek estradasi, xalq ohangi yoki shashmaqom yaxshi mos keladi; bolalar uchun — quvnoq pop.",
    faq: [
      {
        question: "Hayit tabrigi qoʻshigʻi qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Hayit qachon?",
        answer:
          "Sanani har yili Oʻzbekiston musulmonlari idorasi eʼlon qiladi, shuning uchun bu sahifada sana yozilmagan. Qoʻshiqni oldindan buyurtma qilib, Hayit kuni yuborishingiz mumkin.",
      },
      {
        question: "Qoʻshiqda duo boʻladimi?",
        answer:
          "Yoʻq. Qoʻshiq oilaviy tabrik boʻladi: yaqiningizning ismi, oilangiz odatlari va tilaklaringiz bilan. Duo va diniy matnlar qoʻshiqqa yozilmaydi.",
      },
    ],
  },
};
