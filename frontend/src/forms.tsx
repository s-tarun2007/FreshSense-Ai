import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { ArrowRight, Camera, ScanLine, Upload, X } from "lucide-react";
import { api, crops, friendly, uuid, when, type Batch, type Scan } from "./api";

export function Modal({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const dlg = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dlg.current?.showModal();
  }, []);
  return (
    <dialog ref={dlg} onCancel={close}>
      <header>
        <h2>{title}</h2>
        <button aria-label="Close" onClick={close} className="icon">
          <X size={20} />
        </button>
      </header>
      {children}
    </dialog>
  );
}
export function Notice({ error }: { error: string }) {
  return error ? (
    <p role="alert" className="error">
      {error}
    </p>
  ) : null;
}
const values = (e: FormEvent<HTMLFormElement>) => new FormData(e.currentTarget);
export function Intake({ done }: { done: (id: string) => void }) {
  const [name, setName] = useState(""),
    [barcode, setBarcode] = useState(""),
    [source, setSource] = useState(""),
    [ocr, setOcr] = useState(""),
    [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  const [id] = useState(uuid);
  async function lookup() {
    setBusy(true);
    setErr("");
    setSource("");
    try {
      const p = await api<{ name: string; brands: string }>(
        "/products/" + encodeURIComponent(barcode),
      );
      setName(p.name);
      setSource("Open Food Facts · " + p.brands);
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  async function read(file?: File) {
    if (!file) return;
    const f = new FormData();
    f.set("photo", file);
    setBusy(true);
    setErr("");
    try {
      setOcr(
        (await api<{ text: string }>("/ocr", "POST", f)).text ||
          "No legible text found.",
      );
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = values(e);
    setBusy(true);
    setErr("");
    try {
      const b = await api<Batch>("/batches", "POST", {
        request_id: id,
        name,
        zone: f.get("zone"),
        crop: f.get("crop"),
        lot: f.get("lot"),
        barcode: barcode || null,
        expiry: f.get("expiry") || null,
        max_temp_c: f.get("limit") ? Number(f.get("limit")) : null,
      });
      done(b.id);
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit}>
      <details>
        <summary>Read a barcode or package label</summary>
        <div className="inset">
          <label>
            Barcode number
            <div className="inline">
              <input
                value={barcode}
                onChange={(e) => {
                  setBarcode(e.target.value);
                  setSource("");
                }}
                inputMode="numeric"
              />
              <button
                type="button"
                disabled={busy || !barcode}
                onClick={lookup}
              >
                Look up
              </button>
            </div>
          </label>
          {source && <small>{source}</small>}
          <label>
            Label photo for OCR
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              onChange={(e) => read(e.target.files?.[0])}
            />
          </label>
          {ocr && (
            <div className="readout">
              <b>Check the text against the package</b>
              <pre>{ocr}</pre>
            </div>
          )}
        </div>
      </details>
      <label>
        Batch name
        <input
          required
          maxLength={100}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Cavendish bananas"
        />
      </label>
      <div className="formgrid">
        <label>
          Produce type
          <select name="crop">
            {crops.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Storage zone
          <input
            required
            name="zone"
            placeholder="e.g. Cold room A"
            maxLength={100}
          />
        </label>
        <label>
          Printed date
          <input name="expiry" type="date" />
        </label>
        <label>
          Lot reference
          <input name="lot" maxLength={80} />
        </label>
      </div>
      <label>
        Upper storage limit (°C), if specified
        <input
          type="number"
          step="any"
          min="-50"
          max="100"
          name="limit"
          placeholder="From your storage specification"
        />
      </label>
      <Notice error={err} />
      <button className="primary" disabled={busy}>
        {busy ? "Working…" : "Save batch"}
        <ArrowRight size={16} />
      </button>
    </form>
  );
}
export function ScanForm({
  batches,
  selected,
  done,
}: {
  batches: Batch[];
  selected: string;
  done: (scan: Scan) => void;
}) {
  const [batch, setBatch] = useState(selected || batches[0]?.id),
    [file, setFile] = useState<File | null>(null),
    [preview, setPreview] = useState(""),
    [busy, setBusy] = useState(false),
    [err, setErr] = useState("");
  const [id] = useState(uuid);
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setErr("");
    const data = new FormData();
    data.set("photo", file);
    data.set("request_id", id);
    try {
      done(await api<Scan>("/batches/" + batch + "/scans", "POST", data));
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit}>
      <label>
        Batch
        <select value={batch} onChange={(e) => setBatch(e.target.value)}>
          {batches.map((b) => (
            <option value={b.id} key={b.id}>
              {b.name} · {b.zone}
            </option>
          ))}
        </select>
      </label>
      <label className="upload">
        {preview ? (
          <img src={preview} alt="Selected produce" />
        ) : (
          <Camera size={35} />
        )}
        <span>{file ? file.name : "Choose a produce photo"}</span>
        <small>JPEG, PNG or WebP · Up to 5 MB</small>
        <input
          aria-label="Produce photo"
          type="file"
          accept="image/jpeg,image/png,image/webp"
          required
          onChange={(e) => setFile(e.target.files?.[0] || null)}
        />
      </label>
      <p className="muted">
        Photograph one item of the selected produce type in even light. Each
        observation keeps the photo and recent zone readings.
      </p>
      <Notice error={err} />
      <button className="primary" disabled={!file || busy}>
        <ScanLine size={18} />
        {busy ? "Analysing photo…" : "Analyse photo"}
      </button>
    </form>
  );
}
export function Evidence({
  s,
  updated,
}: {
  s: Scan;
  updated: (s: Scan) => void;
}) {
  const [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const note = values(e).get("note");
    setBusy(true);
    try {
      updated(await api<Scan>("/scans/" + s.id + "/review", "POST", { note }));
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="evidence">
        <img
          src={"/api/scans/" + s.id + "/photo"}
          alt={"Observation of " + s.name}
        />
        <div>
          <small>{when(s.created)}</small>
          <h3>{s.name}</h3>
          <span className={"pill " + (s.reasons.length ? "amber" : "")}>
            {s.vision.label || "Outside model scope"}
          </span>
        </div>
      </div>
      <section className="facts">
        <h4>Observation evidence</h4>
        {s.vision.status === "inferred" && (
          <p>
            MobileNetV2 · model output{" "}
            {Math.round((s.vision.model_score || 0) * 100)}% ·{" "}
            {s.vision.latency_ms} ms
          </p>
        )}
        <p>
          {s.sensor
            ? "Zone reading · " +
              s.zone +
              " · " +
              when(s.sensor.measured) +
              " · " +
              (s.sensor.temp_c ?? "—") +
              " °C"
            : "No zone reading in the preceding 15 minutes."}
        </p>
        {s.reasons.map((r) => (
          <p key={r}>• {r}</p>
        ))}
        {s.sensor && (
          <p>
            Relative humidity · {s.sensor.humidity_pct ?? "—"}% · BME688 gas
            resistance · {s.sensor.gas_ohm ?? "—"} Ω · MQ-135 ADC ·{" "}
            {s.sensor.mq135_adc ?? "—"}
          </p>
        )}
        {s.comparison ? (
          <div className="baseline">
            <img
              src={"/api/scans/" + s.comparison.baseline_id + "/photo"}
              alt="First batch observation"
            />
            <p>
              Compared with the first photo
              <br />
              RGB histogram distance · {s.comparison.colour_distance.toFixed(
                3,
              )}{" "}
              / 1<small>Lighting and background can change this value.</small>
            </p>
          </div>
        ) : (
          <p>First photo reference for this batch.</p>
        )}
        <small>
          Visual appearance supports inspection. A photo cannot establish food
          safety or remaining shelf life.
        </small>
      </section>
      {s.review ? (
        <div className="readout">
          <b>Inspection recorded</b>
          <p>{s.review.note}</p>
        </div>
      ) : (
        <form onSubmit={submit}>
          <label>
            Inspection note
            <input
              name="note"
              required
              maxLength={100}
              placeholder="What did you observe or do?"
            />
          </label>
          <Notice error={err} />
          <button disabled={busy}>Save inspection note</button>
        </form>
      )}
    </>
  );
}
export function DeviceForm({ saved }: { saved: () => void }) {
  const [token, setToken] = useState(""),
    [err, setErr] = useState(""),
    [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = values(e);
    setBusy(true);
    try {
      const r = await api<{ token: string }>("/devices", "POST", {
        name: f.get("name"),
        zone: f.get("zone"),
      });
      setToken(r.token);
      saved();
    } catch (e) {
      setErr(friendly(e));
    } finally {
      setBusy(false);
    }
  }
  if (token)
    return (
      <div className="readout">
        <h3>Device token</h3>
        <p>
          Copy this token to the ESP32 now. Send it as a Bearer token to{" "}
          <code>POST /api/telemetry</code>.
        </p>
        <input
          aria-label="Device token"
          value={token}
          readOnly
          onFocus={(e) => e.target.select()}
        />
      </div>
    );
  return (
    <form onSubmit={submit}>
      <label>
        Device name
        <input name="name" required placeholder="ESP32 node 01" />
      </label>
      <label>
        Storage zone
        <input
          name="zone"
          required
          placeholder="Match the batch storage zone"
        />
      </label>
      <Notice error={err} />
      <button className="primary" disabled={busy}>
        <Upload size={16} />
        Register device
      </button>
    </form>
  );
}
