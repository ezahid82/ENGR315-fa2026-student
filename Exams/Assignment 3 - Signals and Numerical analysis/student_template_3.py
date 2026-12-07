"""
CULMINATING ASSIGNMENT 3: Musical Note Detection

Create a program which detects the note being played from the given audio file based on its frequency.
It is up to you to employ an appropriate methodology to process the audio signal and detect the note.
The relevant data file is named "Guitar-note-1.wav" and is located in data > musical-notes.
In the same directory, we also provide a reference for the corresponding frequencies of each note.

Your code needs to be successful as well as sufficiently commented/documented to receive full credit.
We have provided a possible method for converting the .wav file to usable data below.
All file paths need to be relative and execute from this file's directory;
the Visual Studio Code setting "Python > Terminal: Execute in File Dir" 
must be enabled in File > Preferences > Settings.

See Canvas for additional requirements.
"""

# Tools for reading, analyzing, and plotting audio.
import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from scipy.io import wavfile
# These SciPy functions estimate the note period and filter the waveform.
from scipy.signal import butter, correlate, sosfiltfilt


# Go up two folders from the assignment folder, then into the shared data folder.
# Enable "Python: Execute in File Dir" so these relative paths resolve correctly.
data_directory = Path(r"..\..\data\musical-notes")
reference_path = data_directory / "note-frequencies-reference.csv"  # Note lookup.


def load_note_reference(file_path):
    """Return a list of (note name, frequency in Hz) pairs from the CSV."""
    notes = []

    with file_path.open("r", newline="", encoding="utf-8") as csv_file:
        rows = csv.reader(csv_file)
        # Skip the two CSV heading rows.
        next(rows, None)  # Skip the column-heading row.
        next(rows, None)  # Skip the units row.

        for row in rows:
            # Save each note name with its reference frequency in Hertz.
            note_name = row[0].strip()
            note_frequency = float(row[1])
            notes.append((note_name, note_frequency))

    if not notes:
        raise ValueError(f"No note frequencies were found in {file_path}.")

    return notes


def to_mono(samples):
    """Convert mono or stereo WAV samples to a floating-point mono signal."""
    signal = np.asarray(samples, dtype=np.float64)  # Convert samples to floats.

    if signal.ndim == 2:
        # Average the left and right channels into a single signal.
        signal = signal.mean(axis=1)  # Combine stereo channels.

    if signal.ndim != 1:
        raise ValueError("Expected a mono or stereo WAV file.")

    return signal


def plot_recording(file_path, sample_rate, original, processed, frequency, note):
    """Save a full-duration plot and a five-period original/processed detail."""
    # Each index in the audio array represents one sample at this time.
    time = np.arange(len(original)) / sample_rate  # Sample indices in seconds.

    # Task 1: plot the original audio signal over its full duration.
    figure, axis = plt.subplots(figsize=(10, 4))
    # The original signal has not been band-pass filtered.
    axis.plot(time, original, label="Original audio signal")
    # Add a descriptive title and identify each axis.
    axis.set_title(f"{file_path.name}: Full-Duration Signal")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Amplitude")
    axis.legend()
    axis.grid(True)
    figure.tight_layout()
    figure.savefig(f"{file_path.stem}_full_duration.png", dpi=300)  # Save Task 1 plot.

    # Task 2: compare the original and processed signals over five periods.
    # A period is 1/frequency seconds; this selects 2.5 periods on each side.
    half_window = int(np.ceil(2.5 * sample_rate / frequency))
    # Center the detail view in the middle of the recording.
    center = len(original) // 2
    # Keep the selected sample range inside the recording.
    start = max(0, center - half_window)
    stop = min(len(original), center + half_window)

    figure, axis = plt.subplots(figsize=(10, 4))
    axis.plot(time[start:stop], original[start:stop], label="Original")
    axis.plot(time[start:stop], processed[start:stop], label="Band-pass filtered")
    axis.set_title(f"{file_path.name}: Original and Processed Signal ({note})")
    axis.set_xlabel("Time (s)")
    axis.set_ylabel("Amplitude")
    axis.legend()
    axis.grid(True)
    figure.tight_layout()
    figure.savefig(f"{file_path.stem}_detail.png", dpi=300)  # Save Task 2 plot.

    # Display both plots.
    plt.show()


def analyze_signal(samples, sample_rate):
    """Estimate the fundamental, then filter the signal around that frequency."""
    # Keep the original for plotting and remove its average offset for analysis.
    original_signal = to_mono(samples)
    signal = original_signal - np.mean(original_signal)  # Remove any DC offset.

    # Analyze the middle 60%, avoiding silence and the note's edges.
    signal = signal[int(0.2 * len(signal)):int(0.8 * len(signal))]
    if len(signal) < 100 or not np.any(signal):
        raise ValueError("The WAV file does not contain enough usable audio.")

    # Autocorrelation compares the signal to delayed copies of itself.
    # Its strongest repeating pattern indicates the note's period.
    autocorrelation = correlate(signal, signal, mode="full", method="fft")

    # Keep only nonnegative sample delays (lags).
    autocorrelation = autocorrelation[len(signal) - 1:]

    # Search for periods corresponding to 20–2000 Hz.
    first_lag = max(1, int(sample_rate / 2000))
    last_lag = min(len(autocorrelation) - 1, int(sample_rate / 20))
    if first_lag > last_lag:
        raise ValueError("The recording is too short to estimate its frequency.")

    # Find the lag with the strongest repeat.
    best_lag = first_lag
    for lag in range(first_lag + 1, last_lag + 1):
        if autocorrelation[lag] > autocorrelation[best_lag]:
            best_lag = lag

    # Task 3: convert the detected period into the note's main frequency.
    # Frequency in Hertz equals samples per second divided by samples per period.
    frequency = sample_rate / best_lag

    # Band-pass around the fundamental for the detail plot.
    # These cutoffs keep nearby frequencies while reducing higher harmonics.
    low_cutoff = max(1.0, 0.7 * frequency)
    high_cutoff = min(1.3 * frequency, 0.95 * sample_rate / 2)  # Below Nyquist.

    if high_cutoff <= low_cutoff:
        raise ValueError("The sample rate is too low to filter this note.")

    # a stable Butterworth band-pass filter.
    sos = butter(4, [low_cutoff, high_cutoff], btype="bandpass",
                 fs=sample_rate, output="sos")

    # Filter both directions to avoid shifting the waveform.
    filtered_signal = sosfiltfilt(sos, original_signal - np.mean(original_signal))
    return frequency, original_signal, filtered_signal


def main():
    # Read the reference notes once; use them to label each recording.
    notes = load_note_reference(reference_path)
    results = []  # Store filename, frequency, and note for the table.
    plot_file_path = None

    # Analyze all five recordings.
    for number in range(1, 6):
        wav_path = data_directory / f"Guitar-note-{number}.wav"

        # Read the audio samples and the rate at which they were recorded.
        sample_rate, samples = wavfile.read(wav_path)  # Sampling rate and audio samples.

        # Task 3: estimate the main frequency of the recording.
        frequency, original, processed = analyze_signal(samples, sample_rate)

        # Task 3: find the closest note in the reference table.
        # Start with the first note, then replace it if a closer one is found.
        closest_note_name = notes[0][0]
        closest_note_frequency = notes[0][1]
        smallest_difference = abs(np.log2(frequency / closest_note_frequency))

        for note_name, note_frequency in notes:
            difference = abs(np.log2(frequency / note_frequency))
            if difference < smallest_difference:
                smallest_difference = difference
                closest_note_name = note_name

        note_name = closest_note_name
        results.append((wav_path.name, frequency, note_name))

        # Save Guitar-note-1 data for the plots.
        if number == 1:
            plot_file_path = wav_path
            plot_sample_rate = sample_rate
            plot_original = original
            plot_processed = processed
            plot_frequency = frequency
            plot_note_name = note_name

    # Print the results table.
    print(f"{'File name':<22} {'Detected frequency (Hz)':>24} {'Note':>8}")
    print("-" * 57)
    for file_name, frequency, note_name in results:
        print(f"{file_name:<22} {frequency:>24.2f} {note_name:>8}")

    if plot_file_path is not None:
        plot_recording(
            # the first recording's data is used for the plots.
            plot_file_path,
            plot_sample_rate,
            plot_original,
            plot_processed,
            plot_frequency,
            plot_note_name,
        )


if __name__ == "__main__":
    main()
