# HarmanPod

**An offline headphone EQ workbench for my portable e-paper player.**

I built my [EPD music player](https://github.com/LightestDark/EPD-Player) to make listening more deliberate, without relying on a phone. HarmanPod explores the next step: how much of a headphone's tonal response can be corrected using two simple tone controls, and how much more flexibility a five-band parametric equaliser provides.

The comparison is inspired by the [Douk Audio K5](https://doukaudio.com/products/douk-audio-k5-usb-dac-headphone-amplifier-opt-digital-to-analog-converter-dsd256), which offers bass and treble adjustment alongside a Pure bypass. This is an independent virtual experiment, not a measurement of the K5 or any physical headphones. The supplied IEM response and target are synthetic; the latter is Harman-inspired, not the official Harman target.

![Five-band EQ in HarmanPod](screenshot_peq.png)

## What it does

- Imports frequency-response and target CSV files (20 Hz–20 kHz).
- Compares flat playback, two simulated tone controls, and a five-band PEQ fit using bounded least squares.
- Shows the corrected response, residual error and recommended digital preamp reduction.
- Exports reusable JSON and CamillaDSP v3 configuration fragments at 48 kHz.

## Results

The following values come from the seeded synthetic response, not physical measurements. Error is RMS over 400 log-spaced frequency points with overall level removed.

| Mode | RMS error | Reduction vs flat | Suggested digital preamp |
|---|---:|---:|---:|
| Flat | 2.45 dB | 0% | 0.0 dB |
| K5-inspired tone control | 1.78 dB | 28% | −1.5 dB |
| Five-band PEQ | 0.13 dB | 95% | −5.1 dB |

![Expected frequency response](1_response.png)

The two shelves improve broad tonal balance but cannot fully correct narrow peaks and dips. The five-band fit produces a much closer match for this particular synthetic dataset; the result is optimistic because the dataset was built from smooth mathematical shapes, and it does not establish an audible improvement.

![Residual error](2_error.png)

### Headroom matters

A full-scale sine at the peak-gain frequency reaches 1.59 times digital full scale with the PEQ and no preamp. The suggested −5.1 dB preamp reduces the steady-state sine peak to 0.89. A full-scale square wave still produces a peak of 1.16, so the suggested setting is **not a universal clipping guarantee**. The finite impulse-response estimate gives a more conservative value of approximately −7 dB for this preset; it is not a measured true-peak limiter.

![Headroom test](4_headroom.png)

## Reproduce the experiment

Download [the complete source, data, presets and results](HarmanPod-Complete.zip), extract it, then run from the extracted `harmanpod` directory:

```bash
python -m pip install -r requirements.txt
python harmanpod.py
python -m unittest -v
python make_demo.py
```

The last command requires FFmpeg and regenerates the seeded data, figures, presets and demonstration. A desktop Matplotlib backend is needed for the interactive app; CSV selection uses Tk. For custom data, use `python harmanpod.py my_iem.csv my_target.csv`. Both CSV files use the header `frequency_hz,db`; real data and target curves should share a measurement rig and provenance.

The source files are also visible individually in this repository. [Demo video](Demo.mp4) · [Full result tables](results.md) · [Filter curves](3_filters.png) · [Two-knob mode](screenshot_k5.png).

## Verification and next steps

The five supplied unit-test methods passed when rerun locally, covering unity/bypass, filter gain, sine clipping prevention, preset validation/reload and invalid CSVs. The two fitted errors were independently reproduced from the supplied CSVs. The [AudioBench project](https://github.com/LightestDark/AudioBench) provides a route for subsequent physical DAC and amplifier characterisation.

The virtual K5 approximation uses illustrative shelves at 150 Hz and 6 kHz; the actual circuit's transfer functions and knob positions have not been measured. The preamp setting concerns digital EQ, not the K5 analogue knobs. CamillaDSP/MPD integration on the EPD player remains untested. A future physical comparison would use documented response data and controlled measurements rather than relying on this model.

Project by Abdul Wase Khawar. AI-assisted virtual prototype; independent and not affiliated with Douk Audio or Harman.
