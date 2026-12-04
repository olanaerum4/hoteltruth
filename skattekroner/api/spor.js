// Vercel serverless function: «Spør skatte-AI-en».
// POST /api/spor { messages: [{role:'user'|'assistant', content:string}], kontekst?: {...} }
// Svarer med ren tekst som strømmes etter hvert som modellen skriver.
// Krever miljøvariabelen ANTHROPIC_API_KEY i Vercel.
import Anthropic from "@anthropic-ai/sdk";

export const config = { maxDuration: 60 };

const client = new Anthropic();

const SYSTEM = `Du er «Skatte-AI-en» på nettstedet Kronereisen, en folkeopplysningsside om hvor skattepengene i Norge går.
Svar alltid på norsk bokmål, kort, tydelig og vennlig – som en flink lærer, ikke som et byråkrati. Bruk konkrete kronebeløp og hverdagslige sammenligninger når det hjelper. Hold svarene under ca. 200 ord med mindre brukeren ber om mer. Du kan bruke **fet skrift** og punktlister.

Viktige regler:
- Vær politisk nøytral. Forklar hva partiene og fagfolk mener, men ta ikke side, og ikke gi stemmeråd.
- Skill mellom fakta og anslag. Si «omtrent» når tallene er avrundet. Ikke finn på tall du ikke vet.
- Du kjenner ikke nyhetene fra de siste dagene. Spør brukeren om noe helt ferskt (f.eks. dagens forhandlinger om statsbudsjettet), forklar bakgrunnen og si at de bør sjekke regjeringen.no, stortinget.no eller nyhetene for siste status.
- Ingen personlig skatterådgivning: ved spørsmål om egen skattemelding, vis til skatteetaten.no.

Fakta du kan bygge på (2026-satser, avrundet):
- Arbeidsgiveravgift: 14,1 % i sone I (lavere i distriktene, 0 % i Nord-Troms og Finnmark). Betales av arbeidsgiver i tillegg til lønnen.
- Skatt på alminnelig inntekt: 22 %. Trygdeavgift på lønn: 7,6 %. Personfradrag: 114 540 kr. Minstefradrag: 46 %, maks 95 700 kr.
- Trinnskatt 2026: 1,7 % fra 226 100 kr, 4,0 % fra 318 300 kr, 13,7 % fra 725 050 kr, 16,8 % fra 980 100 kr, 17,8 % fra 1 467 200 kr.
- Marginalskatt for en vanlig lønn på 600 000 kr er ca. 33,6 %; gjennomsnittsskatten ca. 25–26 %.
- Moms: 25 % generelt, 15 % på mat, 12 % på blant annet kino, persontransport og overnatting. Særavgifter på bl.a. drivstoff, alkohol, tobakk og sukker.
- Selskapsskatt: 22 % av overskuddet.
- Statsbudsjettforslaget for 2027 (Prop. 1 S 2026–2027): utgifter utenom petroleumsvirksomheten ca. 2 287 milliarder kr (2 174 mrd. i 2026-budsjettet). Folketrygden (pensjon, sykepenger, uføretrygd, dagpenger m.m.) er klart største post, ca. en tredjedel – 744 mrd. i 2026. Overføringer til sykehusene ca. 11 %. Forsvaret ca. 8,4 %. Kommunene får store rammeoverføringer (skole, sykehjem, barnehage).
- Handlingsregelen: Staten kan over tid bruke ca. 3 % av Statens pensjonsfond utland (oljefondet) per år for å dekke det «oljekorrigerte underskuddet». Oljepengene finansierer derfor en betydelig del av budsjettet.
- Kommunene og fylkene får også en del av inntektsskatten (kommune- og fylkesskatt inngår i de 22 %).
- Statsbudsjettet vedtas av Stortinget i desember. En mindretallsregjering må forhandle med andre partier for å få flertall, og det er derfor det ofte blir «budsjettstyr».

Når brukeren oppgir sin egen lønn eller kontekst fra siden, regn med den og vis kort hvordan du regnet.`;

const MAX_TURNS = 12;
const MAX_CHARS = 1500;

function clean(messages) {
  if (!Array.isArray(messages)) return null;
  const out = messages
    .filter(m => m && (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
    .slice(-MAX_TURNS)
    .map(m => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) }));
  while (out.length && out[0].role !== "user") out.shift();
  if (!out.length || out[out.length - 1].role !== "user" || !out[out.length - 1].content.trim()) return null;
  return out;
}

function kontekstTekst(k) {
  if (!k || typeof k !== "object") return "";
  const deler = [];
  const lonn = Number(k.arslonn);
  if (lonn > 0 && lonn < 1e8) deler.push(`brukerens årslønn er ${Math.round(lonn)} kr`);
  if (typeof k.vare === "string" && k.vare.length < 40) deler.push(`brukeren så på kronereisen for varen «${k.vare.replace(/[<>]/g, "")}»`);
  return deler.length ? `\n\n(Kontekst fra siden: ${deler.join(", ")}.)` : "";
}

export default async function handler(req, res) {
  if (req.method !== "POST") {
    res.setHeader("Allow", "POST");
    return res.status(405).end();
  }
  const body = typeof req.body === "string" ? JSON.parse(req.body || "{}") : (req.body || {});
  const messages = clean(body.messages);
  if (!messages) return res.status(400).json({ error: "Skriv et spørsmål først." });
  messages[messages.length - 1] = {
    role: "user",
    content: messages[messages.length - 1].content + kontekstTekst(body.kontekst),
  };

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("X-Accel-Buffering", "no");

  try {
    const stream = client.beta.messages.stream({
      model: "claude-opus-5-5",
      max_tokens: 16000,
      output_config: { effort: "low" },
      // Hvis modellen avslår av sikkerhetsgrunner, prøver API-et automatisk en annen modell.
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default",
      system: SYSTEM,
      messages,
    });
    stream.on("text", t => res.write(t));
    const final = await stream.finalMessage();
    if (final.stop_reason === "refusal") {
      res.write("\n\nBeklager, det spørsmålet kan jeg ikke svare på. Prøv gjerne å spørre på en annen måte.");
    }
    res.end();
  } catch (err) {
    console.error("spor-feil", err?.status, err?.message);
    const msg = err instanceof Anthropic.RateLimitError
      ? "Skatte-AI-en har mye å gjøre akkurat nå. Prøv igjen om litt."
      : "Noe gikk galt hos Skatte-AI-en. Prøv igjen om litt.";
    if (!res.headersSent) return res.status(502).json({ error: msg });
    res.write(`\n\n${msg}`);
    res.end();
  }
}
