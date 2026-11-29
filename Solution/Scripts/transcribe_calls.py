"""Transcribe a folder of WAV recordings with faster-whisper on the CPU."""
import argparse
import csv
from pathlib import Path


def timestamp(seconds):
    minutes, milliseconds = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f'{hours:02}:{minutes:02}:{seconds:02}.{milliseconds:03}'


def decode_recording(path, sample_rate):
    # Decode explicitly to support both older and newer PyAV releases.
    import av
    import numpy as np
    resampler = av.AudioResampler(format='s16', layout='mono', rate=sample_rate)
    with av.open(str(path), mode='r') as container:
        frames = [frame.to_ndarray().ravel()
                  for source in container.decode(audio=0)
                  for frame in resampler.resample(source)]
        frames.extend(frame.to_ndarray().ravel() for frame in resampler.resample(None))
    if not frames:
        raise ValueError(f'No audio found in {path.name}.')
    return np.concatenate(frames).astype(np.float32) / 32768.0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True, help='Folder of WAV recordings.')
    parser.add_argument('--output', type=Path, required=True, help='Output transcript CSV.')
    parser.add_argument('--model', default='small.en', help='Default: small.en, as used in the case.')
    args = parser.parse_args()
    recordings = sorted(p for p in args.input.iterdir() if p.is_file() and p.suffix.lower() == '.wav')
    if not recordings:
        parser.error('No WAV recordings found.')
    if args.output.exists():
        parser.error('The transcript output already exists. Use a new output path.')
    import truststore
    truststore.inject_into_ssl()
    from faster_whisper import WhisperModel
    print('Loading faster-whisper; the first run downloads the model.', flush=True)
    model = WhisperModel(args.model, device='cpu', compute_type='int8')
    rows = []
    for recording in recordings:
        print(f'Transcribing {recording.name}', flush=True)
        audio = decode_recording(recording, model.feature_extractor.sampling_rate)
        segments, _ = model.transcribe(audio, language='en', condition_on_previous_text=False)
        call_rows = [{'Call ID': recording.stem, 'Start Time': timestamp(s.start),
                      'End Time': timestamp(s.end), 'Transcript': s.text.strip()}
                     for s in segments if s.text.strip()]
        if not call_rows:
            raise ValueError(f'No speech transcribed for {recording.name}.')
        rows.extend(call_rows)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temporary = args.output.with_suffix('.csv.tmp')
    with temporary.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=['Call ID','Start Time','End Time','Transcript'])
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(args.output)
    print(f'Saved {len(rows)} segments for {len(recordings)} calls.', flush=True)


if __name__ == '__main__':
    main()
