export type BridgeData = {
  account: {
    currency: string;
    balance: string;
    equity: string;
    free_margin: string;
    observed_at: string;
  };
  quotes: {
    symbol: string;
    bid: string;
    ask: string;
    spread: string;
    observed_at: string;
  }[];
  positions: {
    ticket: string;
    symbol: string;
    side: "BUY" | "SELL";
    volume: string;
    entry_price: string;
    current_price: string;
    stop_loss: string;
    take_profit: string;
    floating_profit: string;
    opened_at: string;
  }[];
};
export type BridgeStatus = {
  state: string;
  received_at: string | null;
  captured_at: string | null;
  valid_until: string | null;
  data: BridgeData | null;
  symbols: string[];
  position_count: number | null;
  execution_eligible: false;
  reconciliation: "UNVERIFIED";
};
const states = [
  "NOT_CONNECTED",
  "DISCONNECTED",
  "UNAVAILABLE",
  "STALE_BROKER_QUOTES",
  "FRESH_OBSERVATION",
];
const object = (v: unknown): Record<string, unknown> => {
  if (!v || typeof v !== "object" || Array.isArray(v))
    throw Error("Invalid bridge object");
  return v as Record<string, unknown>;
};
function stamp(v: unknown): v is string {
  return (
    typeof v === "string" &&
    /(?:Z|\+00:00)$/.test(v) &&
    Number.isFinite(Date.parse(v))
  );
}
function decimal(v: unknown): bigint {
  if (
    typeof v !== "string" ||
    !/^-?\d{1,24}(?:\.\d{1,10})?$/.test(v) ||
    v.replace(/[-.]/g, "").length > 24
  )
    throw Error("Invalid decimal");
  const [whole, fraction = ""] = v.replace("-", "").split(".");
  return (
    BigInt(whole + fraction.padEnd(10, "0")) * (v.startsWith("-") ? -1n : 1n)
  );
}
function symbol(v: unknown): v is string {
  return typeof v === "string" && v.length > 0 && v.length <= 40;
}
export function parseBridgeStatus(value: unknown): BridgeStatus {
  const d = object(value);
  if (
    typeof d.state !== "string" ||
    !states.includes(d.state) ||
    d.execution_eligible !== false ||
    d.reconciliation !== "UNVERIFIED" ||
    !(d.received_at === null || stamp(d.received_at)) ||
    !(d.captured_at === null || stamp(d.captured_at)) ||
    !(d.valid_until === null || stamp(d.valid_until)) ||
    !Array.isArray(d.symbols) ||
    !d.symbols.every(symbol) ||
    new Set(d.symbols).size !== d.symbols.length ||
    (d.position_count !== null &&
      (!Number.isInteger(d.position_count) ||
        (d.position_count as number) < 0 ||
        (d.position_count as number) > 1000))
  )
    throw Error("Invalid bridge status");
  if (d.state !== "FRESH_OBSERVATION") {
    if (
      d.symbols.length !== 0 ||
      d.position_count !== null ||
      d.data !== null ||
      d.valid_until !== null
    )
      throw Error("Unavailable data must remain unknown");
    return d as BridgeStatus;
  }
  if (
    !stamp(d.received_at) ||
    !stamp(d.captured_at) ||
    !stamp(d.valid_until) ||
    d.symbols.length === 0 ||
    d.position_count === null
  )
    throw Error("Missing fresh observation");
  const data = object(d.data),
    account = object(data.account);
  if (
    typeof account.currency !== "string" ||
    !/^[A-Z]{3}$/.test(account.currency) ||
    !stamp(account.observed_at) ||
    !Array.isArray(data.quotes) ||
    data.quotes.length !== d.symbols.length ||
    data.quotes.length > 20 ||
    !Array.isArray(data.positions) ||
    data.positions.length !== d.position_count
  )
    throw Error("Invalid broker data");
  decimal(account.balance);
  decimal(account.equity);
  if (decimal(account.free_margin) < 0n) throw Error("Invalid free margin");
  const dates = [Date.parse(d.captured_at), Date.parse(account.observed_at)];
  const symbols = data.quotes.map((raw) => {
    const q = object(raw);
    if (!symbol(q.symbol) || !stamp(q.observed_at))
      throw Error("Invalid quote");
    const bid = decimal(q.bid),
      ask = decimal(q.ask),
      spread = decimal(q.spread);
    if (bid <= 0n || ask < bid || spread !== ask - bid)
      throw Error("Invalid spread");
    dates.push(Date.parse(q.observed_at));
    return q.symbol;
  });
  if (
    new Set(symbols).size !== symbols.length ||
    !symbols.every((s) => (d.symbols as string[]).includes(s)) ||
    Math.max(...dates) > Date.parse(d.captured_at) ||
    Date.parse(d.captured_at) > Date.parse(d.received_at) ||
    Date.parse(d.received_at) > Date.parse(d.valid_until) ||
    Date.parse(d.valid_until) > Math.min(...dates) + 2000
  )
    throw Error("Invalid observation freshness");
  const tickets = data.positions.map((raw) => {
    const p = object(raw);
    if (
      typeof p.ticket !== "string" ||
      !/^[1-9]\d{0,19}$/.test(p.ticket) ||
      !symbol(p.symbol) ||
      !["BUY", "SELL"].includes(p.side as string) ||
      !stamp(p.opened_at) ||
      Date.parse(p.opened_at) > Date.parse(d.captured_at as string)
    )
      throw Error("Invalid position");
    for (const key of ["volume", "entry_price", "current_price"])
      if (decimal(p[key]) <= 0n) throw Error("Invalid position amount");
    for (const key of ["stop_loss", "take_profit"])
      if (decimal(p[key]) < 0n) throw Error("Invalid protection");
    decimal(p.floating_profit);
    return p.ticket;
  });
  if (new Set(tickets).size !== tickets.length)
    throw Error("Duplicate position");
  return d as BridgeStatus;
}
export function currentBridgeState(data: BridgeStatus, now: number): string {
  if (
    data.received_at &&
    (now < Date.parse(data.received_at) ||
      now - Date.parse(data.received_at) > 15000)
  )
    return "DISCONNECTED";
  if (
    data.state === "FRESH_OBSERVATION" &&
    (!data.valid_until || now > Date.parse(data.valid_until))
  )
    return "STALE_BROKER_QUOTES";
  return data.state;
}
