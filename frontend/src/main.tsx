import {
  useCallback,
  useEffect,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Bell,
  Boxes,
  ChevronRight,
  Cpu,
  LayoutDashboard,
  Leaf,
  LogOut,
  Plus,
  Radio,
  ScanLine,
  Search,
  ShieldCheck,
  Thermometer,
  TriangleAlert,
} from "lucide-react";
import {
  api,
  ApiError,
  empty,
  friendly,
  when,
  workspace,
  type Batch,
  type Scan,
  type Workspace,
} from "./api";
import { DeviceForm, Evidence, Intake, Modal, Notice, ScanForm } from "./forms";
import "@fontsource-variable/dm-sans/wght.css";
import "@fontsource/dm-serif-text/latin-400.css";
import "@fontsource/dm-serif-text/latin-400-italic.css";
import "./style.css";

const nav = [
  ["Overview", LayoutDashboard],
  ["Inventory", Boxes],
  ["Observations", ScanLine],
  ["Inspections", Bell],
  ["Devices", Radio],
] as const;
type Page = (typeof nav)[number][0];
function Brand() {
  return (
    <span className="brand">
      <span className="mark">
        <Leaf size={21} />
      </span>
      FreshSense <em>AI</em>
    </span>
  );
}
function Login({
  enter,
  google,
}: {
  enter: (v: string) => void;
  google: boolean;
}) {
  const [create, setCreate] = useState(false),
    [busy, setBusy] = useState(false),
    [err, setErr] = useState("");
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setErr("");
    setBusy(true);
    const f = new FormData(e.currentTarget);
    try {
      const u = await api<{ email: string }>(
        create ? "/auth/register" : "/auth/login",
        "POST",
        { email: f.get("email"), password: f.get("password") },
      );
      enter(u.email);
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className="authpage">
      <nav>
        <Brand />
      </nav>
      <div className="authgrid">
        <section className="authcopy">
          <span className="kicker">PRODUCE MONITORING</span>
          <h1>
            Freshness,
            <br />
            <i>in focus.</i>
          </h1>
          <p>
            Track produce from intake to inspection with photo analysis and
            storage-zone readings.
          </p>
          <div className="specimen">
            <img
              src="/banana.webp"
              alt="Single banana, an example of supported produce"
            />
            <span>
              REFERENCE SPECIMEN <b>Musa · Banana</b>
            </span>
          </div>
        </section>
        <section className="authcard">
          <span className="mark">
            <ScanLine size={21} />
          </span>
          <h2>{create ? "Create your workspace" : "Workspace sign-in"}</h2>
          <p>
            {create
              ? "Start with your first produce batch."
              : "Access your inventory and observations."}
          </p>
          <form onSubmit={submit}>
            <label>
              Email
              <input type="email" autoComplete="email" name="email" required />
            </label>
            <label>
              Password
              <input
                type="password"
                minLength={10}
                name="password"
                autoComplete={create ? "new-password" : "current-password"}
                required
                placeholder={create ? "At least 10 characters" : undefined}
              />
            </label>
            <Notice error={err} />
            <button className="primary" disabled={busy}>
              {busy ? "Connecting…" : create ? "Create workspace" : "Sign in"}
              <ArrowRight size={16} />
            </button>
          </form>
          {google && (
            <a className="oauth" href="/api/auth/google">
              Continue with Google
            </a>
          )}
          <button
            className="textbtn"
            onClick={() => {
              setCreate(!create);
              setErr("");
            }}
          >
            {create ? "Already registered? Sign in" : "Create a workspace"}
          </button>
        </section>
      </div>
    </main>
  );
}
function Blank({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="blank">
      <Leaf size={21} />
      <strong>{title}</strong>
      <small>{children}</small>
    </div>
  );
}
function ScanRows({ rows, open }: { rows: Scan[]; open: (s: Scan) => void }) {
  return rows.length ? (
    <div>
      {rows.map((s) => (
        <button key={s.id} className="record" onClick={() => open(s)}>
          <img src={"/api/scans/" + s.id + "/photo"} alt="" loading="lazy" />
          <span>
            <b>{s.name}</b>
            <small>
              {s.zone} · {when(s.created)}
            </small>
          </span>
          <span className={"pill " + (s.reasons.length ? "amber" : "")}>
            {s.review
              ? "Reviewed"
              : s.reasons.length
                ? "Inspect"
                : s.vision.label || "Recorded"}
          </span>
          <ChevronRight size={15} />
        </button>
      ))}
    </div>
  ) : (
    <Blank title="No observations yet">
      Upload a photo to start this history.
    </Blank>
  );
}
function BatchRows({
  rows,
  open,
}: {
  rows: Batch[];
  open: (b: Batch) => void;
}) {
  return rows.length ? (
    <div>
      {rows.map((b) => (
        <button className="record" key={b.id} onClick={() => open(b)}>
          <span className="recordicon">
            <Boxes size={18} />
          </span>
          <span>
            <b>{b.name}</b>
            <small>
              {b.zone}
              {b.lot ? " · " + b.lot : ""}
            </small>
          </span>
          <span className={"date " + (b.past_date ? "late" : "")}>
            {b.expiry || "No date"}
          </span>
          <ChevronRight size={15} />
        </button>
      ))}
    </div>
  ) : (
    <Blank title="No batches to display">
      Register a batch to track its printed date and observations.
    </Blank>
  );
}
function History({ batch, open }: { batch?: string; open: (s: Scan) => void }) {
  const [rows, setRows] = useState<Scan[]>([]),
    [more, setMore] = useState(false),
    [err, setErr] = useState(""),
    [busy, setBusy] = useState(true);
  const path =
    "/scans?" + (batch ? "batch=" + encodeURIComponent(batch) + "&" : "");
  useEffect(() => {
    let active = true;
    setBusy(true);
    api<Scan[]>(path + "offset=0")
      .then((r) => {
        if (active) {
          setRows(r);
          setMore(r.length === 200);
          setErr("");
        }
      })
      .catch((e) => active && setErr(friendly(e)))
      .finally(() => active && setBusy(false));
    return () => {
      active = false;
    };
  }, [path]);
  async function next() {
    setBusy(true);
    try {
      const r = await api<Scan[]>(path + "offset=" + rows.length);
      setRows((old) =>
        Array.from(new Map([...old, ...r].map((i) => [i.id, i])).values()),
      );
      setMore(r.length === 200);
      setErr("");
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Notice error={err} />
      {busy && !rows.length ? (
        <p className="muted">Loading observations…</p>
      ) : (
        <ScanRows rows={rows} open={open} />
      )}{" "}
      {more && (
        <button disabled={busy} onClick={next}>
          Load older observations
        </button>
      )}
    </>
  );
}
function App() {
  const [email, setEmail] = useState(""),
    [ready, setReady] = useState(false),
    [google, setGoogle] = useState(false),
    [page, setPage] = useState<Page>("Overview"),
    [data, setData] = useState<Workspace>(empty),
    [busy, setBusy] = useState(true),
    [err, setErr] = useState(""),
    [search, setSearch] = useState(""),
    [modal, setModal] = useState(""),
    [selected, setSelected] = useState(""),
    [scan, setScan] = useState<Scan | null>(null),
    [rev, setRev] = useState(0);
  const reset = useCallback(() => {
    setEmail("");
    setData(empty);
    setPage("Overview");
    setModal("");
    setScan(null);
    setSelected("");
    setSearch("");
  }, []);
  useEffect(() => {
    api<{ google: boolean }>("/health")
      .then((h) => setGoogle(h.google))
      .catch((e) => setErr(friendly(e)));
    api<{ email: string }>("/me")
      .then((u) => setEmail(u.email))
      .catch((e) => {
        if (!(e instanceof ApiError && e.status === 401)) setErr(friendly(e));
      })
      .finally(() => setReady(true));
  }, []);
  const refresh = useCallback(() => setRev((v) => v + 1), []);
  useEffect(() => {
    if (!email) return;
    let active = true,
      inFlight = false;
    async function read() {
      if (inFlight) return;
      inFlight = true;
      try {
        const next = await workspace();
        if (active) {
          setData(next);
          setErr("");
        }
      } catch (e) {
        if (active) {
          setErr(friendly(e));
          if (e instanceof ApiError && e.status === 401) reset();
        }
      } finally {
        inFlight = false;
        if (active) setBusy(false);
      }
    }
    void read();
    const timer = setInterval(read, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [email, rev, reset]);
  async function logout() {
    try {
      await api("/auth/logout", "POST");
      reset();
      setBusy(true);
    } catch (e) {
      setErr(friendly(e));
    }
  }
  function evidence(s: Scan) {
    setScan(s);
    setModal("evidence");
  }
  function openBatch(b: Batch) {
    setSelected(b.id);
    setModal("batch");
  }
  function addScan(id = "") {
    setSelected(id);
    setModal(data.batches.length ? "scan" : "intake");
  }
  const batch = data.batches.find((b) => b.id === selected);
  if (!ready)
    return (
      <main className="loading">
        <Brand />
        <p>Connecting to workspace…</p>
      </main>
    );
  if (!email)
    return (
      <>
        {err && <Notice error={err} />}
        <Login
          enter={(v) => {
            setEmail(v);
            setErr("");
            setBusy(true);
          }}
          google={google}
        />
      </>
    );
  const newest = data.readings[0];
  return (
    <div className="shell">
      <aside>
        <Brand />
        <nav aria-label="Workspace">
          {nav.map(([label, Icon]) => (
            <button
              className={page === label ? "active" : ""}
              key={label}
              onClick={() => setPage(label)}
            >
              <Icon size={18} />
              {label}
              {label === "Inspections" && data.summary.open_alerts > 0 && (
                <sup>{data.summary.open_alerts}</sup>
              )}
            </button>
          ))}
        </nav>
        <div className="account">
          <span className="avatar">{email[0].toUpperCase()}</span>
          <span>
            <b>Workspace</b>
            <small>{email}</small>
          </span>
          <button onClick={logout} className="icon" aria-label="Sign out">
            <LogOut size={16} />
          </button>
        </div>
      </aside>
      <main className="desk">
        <div className="crumb">
          Workspace <ChevronRight size={13} /> {page}
        </div>
        <header className="pagehead">
          <div>
            <span className="kicker">FRESHSENSE WORKSPACE</span>
            <h1>{page === "Overview" ? "Storage overview" : page}</h1>
          </div>
          <button
            className="primary"
            onClick={() =>
              page === "Devices" ? setModal("device") : setModal("intake")
            }
          >
            <Plus size={16} />
            {page === "Devices" ? "Register device" : "Add batch"}
          </button>
        </header>
        <Notice error={err} />
        {busy ? (
          <p>Loading inventory…</p>
        ) : (
          <>
            {page === "Overview" && (
              <>
                <div className="stats">
                  {[
                    [Boxes, "Tracked batches", data.batches.length],
                    [ScanLine, "Observations", data.summary.observations],
                    [
                      TriangleAlert,
                      "Open inspections",
                      data.summary.open_alerts,
                    ],
                    [Cpu, "Registered devices", data.devices.length],
                  ].map(([Icon, label, n]) => {
                    const I = Icon as typeof Boxes;
                    return (
                      <div key={String(label)}>
                        <I size={18} />
                        <span>{String(label)}</span>
                        <b>{String(n)}</b>
                      </div>
                    );
                  })}
                </div>
                <div className="feature">
                  <section>
                    <span className="kicker">VISUAL INSPECTION</span>
                    <h2>Scan your produce</h2>
                    <p>
                      Capture surface condition and link it to the batch
                      history.
                    </p>
                    <button onClick={() => addScan()}>
                      <ScanLine size={16} />
                      {data.batches.length
                        ? "New observation"
                        : "Register first batch"}
                    </button>
                  </section>
                  <div className="featurepic">
                    <img src="/banana.webp" alt="Banana reference specimen" />
                  </div>
                </div>
                <div className="panels">
                  <section className="panel">
                    <div className="panelhead">
                      <h2>Stock rotation</h2>
                      <button
                        className="icon"
                        aria-label="View inventory"
                        onClick={() => setPage("Inventory")}
                      >
                        <ArrowUpRight size={17} />
                      </button>
                    </div>
                    <p className="sub">Earliest printed dates first</p>
                    <BatchRows
                      rows={data.batches.slice(0, 5)}
                      open={openBatch}
                    />
                  </section>
                  <section className="panel">
                    <div className="panelhead">
                      <h2>Latest observations</h2>
                      <Activity size={17} />
                    </div>
                    <ScanRows rows={data.scans.slice(0, 4)} open={evidence} />
                  </section>
                </div>
              </>
            )}
            {page === "Inventory" && (
              <section className="panel">
                <div className="panelhead">
                  <h2>Batch register</h2>
                  <label className="search">
                    <Search size={16} />
                    <input
                      aria-label="Search inventory"
                      placeholder="Search batches"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                    />
                  </label>
                </div>
                <p className="sub">
                  Sorted by printed date · undated batches last
                </p>
                <BatchRows
                  rows={data.batches.filter((b) =>
                    (b.name + " " + b.zone + " " + b.lot)
                      .toLowerCase()
                      .includes(search.toLowerCase()),
                  )}
                  open={openBatch}
                />
              </section>
            )}
            {page === "Observations" && (
              <section className="panel">
                <div className="panelhead">
                  <h2>Observation history</h2>
                  <button onClick={() => addScan()}>
                    <ScanLine size={16} />
                    New observation
                  </button>
                </div>
                <History key={rev} open={evidence} />
              </section>
            )}
            {page === "Inspections" && (
              <section className="panel">
                <div className="panelhead">
                  <h2>Open inspection queue</h2>
                  <ShieldCheck size={19} />
                </div>
                {data.alerts.length ? (
                  <ScanRows rows={data.alerts} open={evidence} />
                ) : (
                  <Blank title="No open inspections">
                    Flagged observations appear here until an inspection note is
                    saved.
                  </Blank>
                )}
              </section>
            )}
            {page === "Devices" && (
              <>
                <section className="panel">
                  <div className="panelhead">
                    <h2>Sensor nodes</h2>
                    <Radio size={18} />
                  </div>
                  {data.devices.length ? (
                    data.devices.map((d) => (
                      <div className="record" key={d.id}>
                        <Cpu size={20} />
                        <span>
                          <b>{d.name}</b>
                          <small>{d.zone}</small>
                        </span>
                        <button
                          onClick={async () => {
                            try {
                              await api("/devices/" + d.id, "DELETE");
                              refresh();
                            } catch (e) {
                              setErr(friendly(e));
                            }
                          }}
                        >
                          Revoke token
                        </button>
                      </div>
                    ))
                  ) : (
                    <Blank title="No devices registered">
                      Register a node to connect its measurements to a storage
                      zone.
                    </Blank>
                  )}
                </section>
                <section className="panel">
                  <div className="panelhead">
                    <h2>Zone telemetry</h2>
                    <Thermometer size={18} />
                  </div>
                  {newest ? (
                    <div className="scroll">
                      <table>
                        <thead>
                          <tr>
                            {[
                              "Zone",
                              "Sample time",
                              "Air °C",
                              "RH %",
                              "Gas Ω",
                              "MQ-135 ADC",
                            ].map((t) => (
                              <th key={t}>{t}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {data.readings.map((r) => (
                            <tr key={r.device + r.id}>
                              <td>{r.zone}</td>
                              <td>{when(r.measured)}</td>
                              <td>{r.temp_c ?? "—"}</td>
                              <td>{r.humidity_pct ?? "—"}</td>
                              <td>{r.gas_ohm ?? "—"}</td>
                              <td>{r.mq135_adc ?? "—"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <Blank title="Awaiting measurements">
                      Readings refresh every 15 seconds.
                    </Blank>
                  )}
                </section>
              </>
            )}
          </>
        )}
      </main>
      {modal && (
        <Modal
          key={modal}
          title={
            (
              {
                intake: "Register a batch",
                scan: "New observation",
                evidence: "Observation details",
                device: "Register a sensor node",
                batch: "Batch details",
              } as Record<string, string>
            )[modal]
          }
          close={() => setModal("")}
        >
          {modal === "intake" && (
            <Intake
              done={(id) => {
                setSelected(id);
                refresh();
                setModal("");
                setPage("Inventory");
              }}
            />
          )}
          {modal === "scan" && (
            <ScanForm
              selected={selected}
              batches={data.batches}
              done={(s) => {
                refresh();
                evidence(s);
              }}
            />
          )}
          {modal === "evidence" && scan && (
            <Evidence
              s={scan}
              updated={(s) => {
                setScan(s);
                refresh();
              }}
            />
          )}
          {modal === "device" && <DeviceForm saved={refresh} />}
          {modal === "batch" && batch && (
            <>
              <span className="kicker">{batch.zone}</span>
              <h3>{batch.name}</h3>
              <div className="facts">
                <p>Produce type · {batch.crop}</p>
                <p>Printed date · {batch.expiry || "Unrecorded"}</p>
                <p>Lot · {batch.lot || "Unrecorded"}</p>
                <p>
                  Upper storage limit ·{" "}
                  {batch.max_temp_c == null
                    ? "Unspecified"
                    : batch.max_temp_c + " °C"}
                </p>
              </div>
              <button className="primary" onClick={() => addScan(batch.id)}>
                <ScanLine size={16} />
                New observation
              </button>
              <h4>Batch history</h4>
              <History batch={batch.id} open={evidence} />
            </>
          )}
        </Modal>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
