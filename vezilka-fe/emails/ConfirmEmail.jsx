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

export default function ConfirmEmail({ firstName, confirmUrl }) {
  return (
    <EmailLayout preview="Потврдете ја вашата сметка на Везилка">
      <Heading style={heading}>
        Здраво{firstName ? ` ${firstName}` : ""}!
      </Heading>
      <Text style={paragraph}>
        Добредојдовте во Везилка - заедницата која го чува и негува
        македонскиот јазик. За да ја активирате вашата сметка и почнете да
        придонесувате, потврдете ја вашата е-пошта со кликање на копчето
        подолу.
      </Text>
      <div style={buttonWrap}>
        <Button href={confirmUrl} style={button}>
          Потврди ја сметката
        </Button>
      </div>
      <Text style={paragraph}>
        Доколку копчето не работи, копирајте го следниот линк во вашиот
        прелистувач:
      </Text>
      <Text style={fallback}>
        <Link href={confirmUrl} style={{ color: "#7a4a2a" }}>
          {confirmUrl}
        </Link>
      </Text>
    </EmailLayout>
  );
}
