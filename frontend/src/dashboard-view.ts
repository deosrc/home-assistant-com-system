import { LitElement, css, html } from "lit";
import { ComSystemApi, errorMessage } from "./api";
import { filtersToQuery, NO_FILTERS } from "./history-filters";
import { sharedStyles } from "./styles";
import type { DashboardData, HomeAssistant } from "./types";

/** Receiver counts and state. */
export class ComSystemDashboard extends LitElement {
  declare hass: HomeAssistant;
  /** The panel's URL path, for links to its other pages. */
  declare prefix: string;
  declare private data?: DashboardData;
  declare private error?: string;

  static properties = {
    hass: { attribute: false },
    prefix: { attribute: false },
    data: { state: true },
    error: { state: true },
  };

  static styles = [
    sharedStyles,
    css`
      .tiles {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(160px, 1fr));
        gap: 12px;
        margin-bottom: 16px;
      }
      .alert {
        display: block;
        margin-bottom: 16px;
      }
      a.card {
        color: inherit;
        text-decoration: none;
      }
      a.card:hover,
      a.card:focus-visible {
        border-color: var(--primary-color);
      }
      .value {
        font-size: 2rem;
        font-weight: 500;
      }
      .value .suffix {
        font-size: 1.25rem;
        font-weight: 400;
        color: var(--secondary-text-color);
      }
    `,
  ];

  private lastSignature?: string;

  constructor() {
    super();
    this.prefix = "/com-system";
  }

  private navigate(ev: MouseEvent, url: string): void {
    // Leave modified clicks to the browser, such as to open a new tab.
    if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
    ev.preventDefault();
    history.pushState(null, "", url);
    // Home Assistant listens for this to update the panel's route.
    window.dispatchEvent(new CustomEvent("location-changed"));
  }

  private renderTile(
    label: string,
    value: string | number,
    title?: string,
    url?: string,
  ) {
    const content = html`<div class="value">${this.renderValue(value)}</div>
      <div class="muted">${label}</div>`;
    return url
      ? html`<a
          class="card"
          href=${url}
          title=${title ?? ""}
          @click=${(ev: MouseEvent) => this.navigate(ev, url)}
          >${content}</a
        >`
      : html`<div class="card" title=${title ?? ""}>${content}</div>`;
  }

  protected updated(): void {
    if (!this.hass) return;
    // Load once hass is set, then refetch when a switch state changes.
    const signature = Object.entries(this.hass.states)
      .filter(([id]) => id.startsWith("switch."))
      .map(([id, s]) => `${id}=${s.state}`)
      .join(",");
    if (signature !== this.lastSignature) {
      this.lastSignature = signature;
      void this.load();
    }
  }

  private async load(): Promise<void> {
    try {
      this.data = await new ComSystemApi(this.hass).dashboard();
      this.error = undefined;
    } catch (err) {
      this.error = errorMessage(err);
    }
  }

  /** The "/" and what follows it (as in 2/3 or 0.1/day) is smaller and muted. */
  private renderValue(value: string | number) {
    const text = String(value);
    const i = text.indexOf("/");
    if (i < 0) return text;
    const head = text.slice(0, i);
    const tail = text.slice(i);
    return html`<span>${head}</span><span class="suffix">${tail}</span>`;
  }

  protected render() {
    if (this.error) {
      return html`<p class="error">${this.error}</p>`;
    }
    const data = this.data;
    if (!data) {
      return html`<p class="muted">Loading…</p>`;
    }
    const h = data.history;
    const pct = (v: number | null) =>
      v === null ? "–" : `${Math.round(v * 1000) / 10}%`;
    const rateWarning = h.rate === null && h.rate_unit === "hour";
    const rate =
      h.rate === null ? "–" : `${Math.round(h.rate * 10) / 10}/${h.rate_unit}`;
    const failed = `${this.prefix}/history${filtersToQuery({
      ...NO_FILTERS,
      result: "failed",
    })}`;
    const failedTitle = "Show the failed notifications";
    const tiles: [string, string | number, string?, string?][] = [
      ["Receivers", `${data.available}/${data.total}`],
      [
        "Notifications per " + h.rate_unit,
        rateWarning ? "⚠" : rate,
        rateWarning
          ? "History is full but covers less than one whole hour."
          : undefined,
      ],
      [
        "Notification success",
        pct(h.notification_success_rate),
        failedTitle,
        failed,
      ],
      ["Receiver success", pct(h.receiver_success_rate), failedTitle, failed],
      ["Filtered by condition", pct(h.stopped_by_condition_rate)],
    ];
    const pending = data.pending_discoveries;
    return html`
      <div>
        ${
          pending
            ? html`<ha-alert class="alert" alert-type="info" id="discoveries">
                ${
                  pending === 1
                    ? "1 receiver is waiting to be added."
                    : `${pending} receivers are waiting to be added.`
                }
                <a href="/config/integrations/integration/com_system"
                  >Review in Devices &amp; services</a
                >
              </ha-alert>`
            : html``
        }
      </div>
      <div class="tiles">
        ${tiles.map((tile) => this.renderTile(...tile))}
      </div>
    `;
  }
}

customElements.define("com-system-dashboard", ComSystemDashboard);
