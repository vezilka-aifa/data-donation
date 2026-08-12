import React from "react";
import {
  Body,
  Container,
  Head,
  Hr,
  Html,
  Img,
  Preview,
  Section,
  Text,
} from "@react-email/components";

const main = {
  backgroundColor: "#faf7f2",
  fontFamily:
    "-apple-system,BlinkMacSystemFont,'Segoe UI','Roboto','Oxygen','Ubuntu','Cantarell','Fira Sans','Droid Sans','Helvetica Neue',sans-serif",
  color: "#2a1f1a",
  margin: 0,
  padding: 0,
};

const container = {
  backgroundColor: "#ffffff",
  borderRadius: "12px",
  margin: "32px auto",
  padding: "32px",
  maxWidth: "560px",
  border: "1px solid #ebe2d4",
};

const logoWrap = { textAlign: "center", marginBottom: "24px" };
const brand = {
  fontSize: "20px",
  fontWeight: 700,
  color: "#7a4a2a",
  margin: "12px 0 0 0",
  letterSpacing: "0.5px",
};

const divider = { borderColor: "#ebe2d4", margin: "32px 0" };

const footer = {
  fontSize: "12px",
  color: "#8a7a6a",
  textAlign: "center",
  lineHeight: "18px",
};

export default function EmailLayout({ preview, children }) {
  return (
    <Html lang="mk">
      <Head />
      {preview ? <Preview>{preview}</Preview> : null}
      <Body style={main}>
        <Container style={container}>
          <Section style={logoWrap}>
            <Img
              src="https://doniraj.vezilka.ai/images/vezilka-logo-v2.png"
              alt="Везилка"
              width={56}
              height={56}
              style={{ margin: "0 auto" }}
            />
            <Text style={brand}>Везилка</Text>
          </Section>
          {children}
          <Hr style={divider} />
          <Text style={footer}>
            Ова е автоматска порака од Везилка. Ако не сте побарале ова дејство,
            можете слободно да го игнорирате овој мејл.
          </Text>
        </Container>
      </Body>
    </Html>
  );
}
