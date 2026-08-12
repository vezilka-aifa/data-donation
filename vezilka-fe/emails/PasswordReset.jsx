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

export default function PasswordReset({ firstName, resetUrl }) {
  return (
    <EmailLayout preview="Ресетирање на лозинка за Везилка">
      <Heading style={heading}>
        Здраво{firstName ? ` ${firstName}` : ""}!
      </Heading>
      <Text style={paragraph}>
        Примивме барање за ресетирање на лозинката на вашата сметка на Везилка.
        Кликнете на копчето подолу за да поставите нова лозинка.
      </Text>
      <div style={buttonWrap}>
        <Button href={resetUrl} style={button}>
          Ресетирај лозинка
        </Button>
      </div>
      <Text style={paragraph}>
        Доколку копчето не работи, копирајте го следниот линк во вашиот
        прелистувач:
      </Text>
      <Text style={fallback}>
        <Link href={resetUrl} style={{ color: "#7a4a2a" }}>
          {resetUrl}
        </Link>
      </Text>
      <Text style={paragraph}>
        Ако не сте го побарале ова, можете слободно да го игнорирате овој мејл -
        вашата лозинка ќе остане непроменета.
      </Text>
    </EmailLayout>
  );
}
