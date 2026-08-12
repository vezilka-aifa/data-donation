import React from "react";
import { Button, Heading, Link, Text } from "@react-email/components";
import EmailLayout from "./components/EmailLayout.jsx";

const heading = {
  fontSize: "22px",
  fontWeight: 700,
  color: "#2a1f1a",
  margin: "0 0 16px 0",
};

const paragraph = {
  fontSize: "15px",
  lineHeight: "24px",
  color: "#3a2f2a",
  margin: "0 0 16px 0",
};

const buttonWrap = { textAlign: "center", margin: "28px 0" };

const button = {
  backgroundColor: "#7a4a2a",
  color: "#ffffff",
  borderRadius: "8px",
  padding: "12px 24px",
  fontWeight: 600,
  textDecoration: "none",
  display: "inline-block",
};

const fallback = {
  fontSize: "13px",
  lineHeight: "20px",
  color: "#6a5a4a",
  wordBreak: "break-all",
};

const muted = {
  fontSize: "13px",
  lineHeight: "20px",
  color: "#6a5a4a",
};

export default function WelcomeWithCancel({ firstName, cancelUrl }) {
  return (
    <EmailLayout preview="Добредојдовте на Везилка - потврда на е-пошта">
      <Heading style={heading}>
        Здраво{firstName ? ` ${firstName}` : ""}!
      </Heading>
      <Text style={paragraph}>
        Некој ја искористи оваа е-пошта за да се регистрира на{" "}
        <Link href="https://doniraj.vezilka.ai/" style={{ color: "#7a4a2a" }}>
          Везилка
        </Link>
        {" "}- заедницата која го чува и негува македонскиот јазик преку
        донирани текстови, ракописи и аудио снимки.
      </Text>
      <Text style={paragraph}>
        Ако вие сте се регистрирале, добредојдовте! Може слободно да го
        игнорирате овој мејл.
      </Text>
      <Text style={paragraph}>
        Ако <strong>НЕ</strong> сте вие, кликнете на копчето подолу за да ја
        отстраните вашата е-пошта од таа сметка:
      </Text>
      <div style={buttonWrap}>
        <Button href={cancelUrl} style={button}>
          Ова не сум јас - отстрани ја мојата е-пошта
        </Button>
      </div>
      <Text style={fallback}>
        <Link href={cancelUrl} style={{ color: "#7a4a2a" }}>
          {cancelUrl}
        </Link>
      </Text>
      <Text style={muted}>
        Линкот важи 90 дена. По кликнувањето, корисникот сè уште ќе има
        пристап до Везилка преку Facebook, но повеќе нема да добива пораки
        на оваа е-адреса.
      </Text>
    </EmailLayout>
  );
}
