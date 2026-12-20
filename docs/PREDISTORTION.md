# PureSignal / adaptive predistortion investigation

PureSignal in Thetis and SmartSignal in FlexRadio are exciter-side adaptive predistortion systems. They need a suitable sample of RF after the power amplifier and a feedback receiver supported by the exciter. SPE's USB and LAN status interface provides scalar readings, not feedback I/Q samples. It cannot implement or verify adaptive predistortion by itself.

## Evidence by hardware

| Equipment | Evidence | Controller support |
|---|---|---|
| Expert 1.5K-FA third series | SPE manual §4.8 documents a rear-panel predistortion sample connector | Candidate for external exciter feedback; verify exact connector and levels |
| Expert 1.5K-FA Taurus | SPE manual §4.8 also documents a predistortion sample connector | Candidate for external exciter feedback; verify exact hardware |
| Expert 1.3K-FA V3 | No manufacturer sample connector confirmation located for this revision | Use manufacturer-approved external sampling hardware if appropriate |
| Expert 1K-FA Taurus / 2K-FA | Dedicated sample output not confirmed for the reviewed revisions | Exact variant and feedback hardware must be established |
| ANAN / Thetis-compatible exciter | Thetis manual §3.9 describes PureSignal and external amplifier couplers | Candidate for a future read-only status adapter if documented |
| FLEX-8000 | FlexRadio documents SmartSignal APD feedback from an external PA | Candidate for a future supported radio integration |
| FLEX-6600M / FLEX-6000 | Current FlexRadio SmartSignal external PA documentation limits APD to FLEX-8000 | No verified SmartSignal support |

## Recommended architecture

The radio's predistortion algorithm owns the feedback loop and adjusts its transmitted waveform. The amplifier continues to select bands, amplify and protect itself as designed. The controller can display SPE scalar telemetry and, if the radio exposes a documented interface, separately display read-only feedback/correction status and the selected RF path. It should never infer correction from forward power, SWR or a firmware filename.

The next implementation dependency is an exciter with documented predistortion capabilities and a supported status API. Validate the exact amplifier's manufacturer-approved RF sample path, isolation, attenuation and the exciter's permitted feedback-input level before connecting any RF feedback. Any commissioning needs an appropriate rated load and measurement equipment, with all hardware protections retained. No custom RF wiring change or automatic transmit/test sequence is included in the editor.

## Primary references

- [SPE Expert 1.5K-FA third series manual, §4.8](https://www.spetlc.com/images/download/1.5K-FA/User.Manual.EXPERT.1.5K-FA-EN-rev.3.2.Third.Series.pdf#page=21)
- [SPE Expert 1.5K-FA Taurus manual, §4.8](https://www.spetlc.com/images/download/1.5K-FA_Taurus/User.Manual.EXPERT.1.5K-TAURUS.EN-rev.1.1.pdf#page=22)
- [Thetis user manual, §3.9](https://www.apache-labs.com/storage/download_file/1756364911_1020_Thetis-manual_1.0.pdf#page=33)
- [FlexRadio SmartSignal external amplifier APD guidance](https://helpdesk.flexradio.com/hc/en-us/articles/49290951647899-Configuring-SmartSignal-APD-for-FlexRadio-8000-and-the-Power-Genius-XL-Amplifier)
