/**
 * Navroʻz — 21 March (KEYWORD_RESEARCH_2026-12 §4 W8): `navroʻz tabriknoma` (G#1), `navroʻz
 * muborak` (Y#9) and the `navroʻz … tabriklari` cluster, medium demand. uz-Latn only. The
 * occasion is the generic `holiday`, so the hub seeds the note with the day's name
 * ("Navroʻz."), as the New Year hub does.
 *
 * **Spelling — OPEN.** The slug follows the rule (ASCII Uzbek Latin, apostrophe dropped, as
 * `/toy`): `/navroz`. The Russian-style `navruz` is also widely typed, and it is the spelling
 * SEO_AND_LLM_SEO_RESEARCH's Trends query uses, but the keyword pass measured only `navroʻz`
 * (§2.1 #28–29). Test both before treating the slug as fixed; move to `/navruz` only if it
 * clearly wins, and record why, since it breaks the slug rule (§4 W8). The copy writes the
 * site's `Navroʻz` (U+02BB) throughout.
 *
 * The measured head `navroʻz bayrami tabriklari` is NOT written into the copy: the brand rule
 * bans the bare common noun next to the Bayram brand on Uzbek pages (bc681be), so the page
 * leads with `Navroʻz tabriklari` / `tabrigi` instead. Never the bare `navroʻz` (the singer
 * Navroʻz Sobirov, §6.1) — always with `tabrigi` / `tabriklari` / `muborak` / `qoʻshiq`.
 */
import type { Language } from "@/i18n";

import type { HubCopy } from "../types";

export const NAVROZ: Partial<Record<Language, HubCopy>> = {
  uz_latn: {
    navLabel: "Navroʻz tabrigi",
    teaser: "21-mart uchun ismi kuylangan tabrik",
    title: "Navroʻz tabriklari — ismi kuylangan qoʻshiq · Bayram",
    description:
      "Navroʻz tabriknomasi oʻrniga — yaqiningiz ismi kuylangan qoʻshiq: onaga, ustozga, doʻstlarga. Navroʻz muborak! Matn bepul, yozib olish {price} soʻm.",
    serviceName: "Navroʻz tabrigi qoʻshigʻi ismi bilan",
    eyebrow: "Navroʻz sovgʻasi",
    h1: "Navroʻz tabrigi — yaqiningiz ismi kuylangan qoʻshiq",
    noteSeed: "Navroʻz.",
    lead: "Bahor kelganini hamma tabriknoma bilan bildiradi. Siz qoʻshiq bilan bildiring.",
    intro: [
      "21-mart arafasida telefonlar bir xil Navroʻz tabriknomalariga toʻlib ketadi: lola, sumalak, «Navroʻz muborak» yozuvi. Ular chiroyli, lekin hammaga bir xil. Bitta odamga atab yozilgan qoʻshiq esa ajralib turadi — unda uning ismi va siz aytmoqchi boʻlgan bahorgi tilaklar kuylanadi.",
      "Siz ism va bir-ikki ogʻiz gap yozasiz: oilangizda Navroʻz qanday oʻtadi, sumalakni kim pishiradi, yangi faslda unga nima tilaysiz. Qoʻshiq matni shu gaplardan yoziladi va ekranga chiqadi; uni yozib olishdan oldin bepul oʻqiysiz. Yoqmasa, boshqasini yozdirasiz.",
    ],
    sections: [
      {
        heading: "Navroʻz tabriklari: kimga va qanday",
        paragraphs: [
          "Yoqqan tabrik soʻzlarini izohga yozing — qoʻshiq matni shular asosida yoziladi, uni koʻrish esa bepul.",
        ],
        items: [
          {
            title: "Onaga va buviga",
            body: "«Navroʻzingiz muborak, onajon! Bahor uyingizga quvonch olib kelsin.» Sumalak pishirgan, dasturxon yozgan onangizga rahmat aytadigan qoʻshiq.",
            link: "mum",
          },
          {
            title: "Ustozga",
            body: "«Hurmatli ustoz, Navroʻz muborak!» Sinf yoki guruh nomidan bitta qoʻshiq — ustozning ismi bilan, hurmat bilan «siz» deb.",
          },
          {
            title: "Hamkasbga",
            body: "«Navroʻz muborak, aziz hamkasb! Yangi fasl ishlaringizga omad olib kelsin.» Jamoa nomidan yuboriladigan quvnoq qoʻshiq.",
          },
          {
            title: "Doʻst va dugonaga",
            body: "«Navroʻzing muborak, dugonajon! Bahor kabi doim yashnab yur.» Birga sayilga chiqqan kunlaringiz haqida.",
          },
          {
            title: "Farzandga",
            body: "Bogʻcha yoki maktabdagi Navroʻz ertaligidan keyin — bolaning ismi kuylangan quvnoq bahor qoʻshigʻi.",
          },
        ],
      },
      {
        heading: "Tabriknoma oʻrniga qoʻshiq",
        paragraphs: [
          "Navroʻz tabriknomasi bir marta koʻriladi va boshqa rasmlar orasida yoʻqoladi. Qoʻshiq esa MP3 fayl boʻlib keladi: uni Telegramda yuborasiz, sumalak sayilida qoʻyib berasiz yoki havola orqali ulashasiz. Eshitgan odam uni saqlab qoʻyadi va qayta tinglaydi.",
        ],
      },
      {
        heading: "Izohga nimalarni yozish kerak",
        paragraphs: [
          "Shu sahifadan boshlasangiz, izohda «Navroʻz» soʻzi turadi — uni oʻchirmang: qoʻshiq qaysi kun uchun ekanini shundan bilamiz. Yoniga bir-ikkita aniq tafsilot qoʻshing: «har yili sumalakni tun boʻyi kavlaydi», «bahorda bogʻda birinchi boʻlib daraxt ekadi», «yangi ishga kirdi».",
        ],
      },
    ],
    how: [
      {
        title: "Ism va izoh",
        body: "Kimga atalganini va u haqda bir-ikki ogʻiz gap yozing. Izohdagi «Navroʻz» soʻzini qoldiring.",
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
      "Navroʻzga xalq ohangi, Oʻzbek estradasi va shashmaqom yaxshi mos keladi; yoshlar uchun — pop yoki raqs elektronikasi.",
    faq: [
      {
        question: "Navroʻz tabrigi qoʻshigʻi qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Qoʻshiq Navroʻz haqida ekanini qayerdan bilasiz?",
        answer:
          "Izohdan. Shu sahifadan boshlasangiz, izohga «Navroʻz» soʻzi oʻzi yoziladi — uni qoldirib, yoniga bir-ikki tilak qoʻshing.",
      },
      {
        question: "Navroʻzga qachongacha buyurtma qilsa boʻladi?",
        answer:
          "Istalgan kuni: qoʻshiq toʻlovdan soʻng darhol yozila boshlaydi. Lekin 21-martga qoldirmang — oldindan tayyorlangan qoʻshiq «Qoʻshiqlarim» boʻlimida saqlanadi va Navroʻz kuni faqat yuborish qoladi.",
      },
    ],
  },
};
