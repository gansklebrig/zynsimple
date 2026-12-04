// ZynSimple DJ-Pult: Tempo, Beatgrid und Tonart eines Titels – genau so, wie Mixxx 2.6 sie selbst ermittelt.
//
// Dieselben Rechenwege wie in Mixxx (Queen-Mary-Beattracker „qm-tempotracker:0“ und Tonart „qm-keydetector:2“
// aus der mitgelieferten qm-dsp, dazu die Beatgrid-Glättung aus Mixxx src/track/beatutils.cpp und die Zerlegung in
// Fenster aus src/analyzer/plugins/buffering_utils.cpp), damit die Bibliothek schon vor dem ersten Laden genau die
// Werte zeigt, die Mixxx beim Laden auch hätte – und Mixxx nichts mehr nachrechnen muss.
//
// Eingabe:  Abtastrate als Argument, auf stdin der ganze Titel als 32-Bit-Float, Stereo, verschränkt
//           (ffmpeg -i titel -f f32le -ac 2 -ar <Original-Abtastrate> -)
// Ausgabe:  eine Zeile JSON: {"frames":…, "bpm":…, "erster_schlag":…, "tonart":…, "wechsel":[[tonart, frame], …]}
//           bpm 0 = kein Tempo erkennbar; tonart 0 = keine Tonart erkennbar
//
// Übersetzen (macht analyse-arbeiter.py von selbst):
//   g++ -O2 -std=c++17 -Dkiss_fft_scalar=double -Iqm-dsp zs-analyse.cpp qm-dsp/... -o zs-analyse
// Für Windows (Analyse am PC, dj/pc/bau-analyse-exe.sh): dieselbe Quelle mit mingw-w64 → dj/pc/bin/zs-analyse-<abdruck>.exe
#include <dsp/keydetection/GetKeyMode.h>
#include <dsp/onsets/DetectionFunction.h>
#include <dsp/tempotracking/TempoTrackV2.h>
#include <maths/MathUtilities.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <map>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

namespace {

// ---- buffering_utils.cpp (Mixxx): Stereo → Mono, überlappende Fenster, erstes Fenster mittig
class Fenster {
  public:
    bool initialize(size_t windowSize, size_t stepSize, std::function<bool(double*, size_t)> callback) {
        m_buffer.assign(windowSize, 0.0);
        m_callback = callback;
        m_windowSize = windowSize;
        m_stepSize = stepSize;
        m_bufferWritePosition = windowSize / 2;
        return m_windowSize > 0 && m_stepSize > 0 && m_stepSize <= m_windowSize;
    }
    bool processStereoSamples(const float* pInput, size_t inputStereoSamples) {
        return processInner(pInput, inputStereoSamples / 2);
    }
    bool finalize() {
        size_t framesToFillWindow = m_windowSize - m_bufferWritePosition;
        size_t numInputFrames = std::max(framesToFillWindow, m_windowSize / 2 - 1);
        return processInner(nullptr, numInputFrames);
    }

  private:
    bool processInner(const float* pInput, size_t numInputFrames) {
        size_t inRead = 0;
        double* pDownmix = m_buffer.data();
        while (inRead < numInputFrames) {
            size_t readAvailable = numInputFrames - inRead;
            size_t writeAvailable = m_windowSize - m_bufferWritePosition;
            size_t numFrames = std::min(readAvailable, writeAvailable);
            if (pInput) {
                for (size_t i = 0; i < numFrames; ++i) {
                    pDownmix[m_bufferWritePosition + i] =
                            (pInput[(inRead + i) * 2] + pInput[(inRead + i) * 2 + 1]) * 0.5;
                }
            } else {
                for (size_t i = 0; i < numFrames; ++i) {
                    pDownmix[m_bufferWritePosition + i] = 0;
                }
            }
            m_bufferWritePosition += numFrames;
            inRead += numFrames;
            if (m_bufferWritePosition == m_windowSize) {
                if (!m_callback(pDownmix, m_windowSize)) {
                    return false;
                }
                for (size_t i = 0; i < (m_windowSize - m_stepSize); ++i) {
                    pDownmix[i] = pDownmix[i + m_stepSize];
                }
                m_bufferWritePosition -= m_stepSize;
            }
        }
        return true;
    }
    std::vector<double> m_buffer;
    size_t m_windowSize = 0, m_stepSize = 0, m_bufferWritePosition = 0;
    std::function<bool(double*, size_t)> m_callback;
};

// ---- beatutils.cpp (Mixxx 2.6): konstante Abschnitte finden, Tempo runden, Phase angleichen
constexpr double kMaxSecsPhaseError = 0.025;
constexpr double kMaxSecsPhaseErrorSum = 0.1;
constexpr int kMaxOutliersCount = 1;
constexpr int kMinRegionBeatCount = 16;

struct Abschnitt {
    double firstBeat;
    double beatLength;
};

std::vector<Abschnitt> retrieveConstRegions(const std::vector<double>& coarseBeats, double sampleRate) {
    if (coarseBeats.size() < 2) {
        return {};
    }
    const double maxPhaseError = kMaxSecsPhaseError * sampleRate;
    const double maxPhaseErrorSum = kMaxSecsPhaseErrorSum * sampleRate;
    int leftIndex = 0;
    int rightIndex = static_cast<int>(coarseBeats.size()) - 1;
    std::vector<Abschnitt> constantRegions;
    while (leftIndex < static_cast<int>(coarseBeats.size()) - 1) {
        double meanBeatLength = (coarseBeats[rightIndex] - coarseBeats[leftIndex]) / (rightIndex - leftIndex);
        int outliersCount = 0;
        double ironedBeat = coarseBeats[leftIndex];
        double phaseErrorSum = 0;
        int i = leftIndex + 1;
        for (; i <= rightIndex; ++i) {
            ironedBeat += meanBeatLength;
            const double phaseError = ironedBeat - coarseBeats[i];
            phaseErrorSum += phaseError;
            if (std::fabs(phaseError) > maxPhaseError) {
                outliersCount++;
                if (outliersCount > kMaxOutliersCount || i == leftIndex + 1) {
                    break;
                }
            }
            if (std::fabs(phaseErrorSum) > maxPhaseErrorSum) {
                break;
            }
        }
        if (i > rightIndex) {
            double regionBorderError = 0;
            if (rightIndex > leftIndex + 2) {
                const double firstBeatLength = coarseBeats[leftIndex + 1] - coarseBeats[leftIndex];
                const double lastBeatLength = coarseBeats[rightIndex] - coarseBeats[rightIndex - 1];
                regionBorderError = std::fabs(firstBeatLength + lastBeatLength - (2 * meanBeatLength));
            }
            if (regionBorderError < maxPhaseError / 2) {
                constantRegions.push_back({coarseBeats[leftIndex], meanBeatLength});
                leftIndex = rightIndex;
                rightIndex = static_cast<int>(coarseBeats.size()) - 1;
                continue;
            }
        }
        rightIndex--;
    }
    constantRegions.push_back({coarseBeats.back(), 0});
    return constantRegions;
}

bool trySnap(double minBpm, double centerBpm, double maxBpm, double fraction, double* pOut) {
    double snapBpm = std::round(centerBpm * fraction) / fraction;
    if (snapBpm > minBpm && snapBpm < maxBpm) {
        *pOut = snapBpm;
        return true;
    }
    return false;
}

bool gueltig(double bpm) {
    return bpm > 0 && std::isfinite(bpm);   // mixxx::Bpm::isValid
}

double roundBpmWithinRange(double minBpm, double centerBpm, double maxBpm) {
    if (!gueltig(minBpm) || !gueltig(centerBpm) || !gueltig(maxBpm)) {
        return centerBpm;
    }
    double snap;
    if (trySnap(minBpm, centerBpm, maxBpm, 1.0, &snap)) {
        return snap;
    }
    if (centerBpm < 85.0 && trySnap(minBpm, centerBpm, maxBpm, 2.0, &snap)) {
        return snap;
    }
    if (centerBpm > 127.0 && trySnap(minBpm, centerBpm, maxBpm, 2.0 / 3.0, &snap)) {
        return snap;
    }
    if (trySnap(minBpm, centerBpm, maxBpm, 3.0, &snap)) {
        return snap;
    }
    if (trySnap(minBpm, centerBpm, maxBpm, 12.0, &snap)) {
        return snap;
    }
    return centerBpm;
}

double makeConstBpm(const std::vector<Abschnitt>& constantRegions, double sampleRate, double* pFirstBeat) {
    int midRegionIndex = 0;
    double longestRegionLength = 0;
    double longestRegionBeatLength = 0;
    for (int i = 0; i < static_cast<int>(constantRegions.size()) - 1; ++i) {
        double length = constantRegions[i + 1].firstBeat - constantRegions[i].firstBeat;
        if (length > longestRegionLength) {
            longestRegionLength = length;
            longestRegionBeatLength = constantRegions[i].beatLength;
            midRegionIndex = i;
        }
    }
    if (longestRegionLength == 0) {
        return 0;
    }
    int longestRegionNumberOfBeats = static_cast<int>((longestRegionLength / longestRegionBeatLength) + 0.5);
    double longestRegionBeatLengthMin = longestRegionBeatLength -
            ((kMaxSecsPhaseError * sampleRate) / longestRegionNumberOfBeats);
    double longestRegionBeatLengthMax = longestRegionBeatLength +
            ((kMaxSecsPhaseError * sampleRate) / longestRegionNumberOfBeats);
    int startRegionIndex = midRegionIndex;

    for (int i = 0; i < midRegionIndex; ++i) {
        const double length = constantRegions[i + 1].firstBeat - constantRegions[i].firstBeat;
        const int numberOfBeats = static_cast<int>((length / constantRegions[i].beatLength) + 0.5);
        if (numberOfBeats < kMinRegionBeatCount) {
            continue;
        }
        const double thisMin = constantRegions[i].beatLength - ((kMaxSecsPhaseError * sampleRate) / numberOfBeats);
        const double thisMax = constantRegions[i].beatLength + ((kMaxSecsPhaseError * sampleRate) / numberOfBeats);
        if (longestRegionBeatLength > thisMin && longestRegionBeatLength < thisMax) {
            const double newLongestRegionLength =
                    constantRegions[midRegionIndex + 1].firstBeat - constantRegions[i].firstBeat;
            double beatLengthMin = std::max(longestRegionBeatLengthMin, thisMin);
            double beatLengthMax = std::min(longestRegionBeatLengthMax, thisMax);
            const int maxNumberOfBeats = static_cast<int>(std::round(newLongestRegionLength / beatLengthMin));
            const int minNumberOfBeats = static_cast<int>(std::round(newLongestRegionLength / beatLengthMax));
            if (minNumberOfBeats != maxNumberOfBeats) {
                continue;
            }
            const int n = minNumberOfBeats;
            const double newBeatLength = newLongestRegionLength / n;
            if (newBeatLength > longestRegionBeatLengthMin && newBeatLength < longestRegionBeatLengthMax) {
                longestRegionLength = newLongestRegionLength;
                longestRegionBeatLength = newBeatLength;
                longestRegionNumberOfBeats = n;
                longestRegionBeatLengthMin = longestRegionBeatLength -
                        ((kMaxSecsPhaseError * sampleRate) / longestRegionNumberOfBeats);
                longestRegionBeatLengthMax = longestRegionBeatLength +
                        ((kMaxSecsPhaseError * sampleRate) / longestRegionNumberOfBeats);
                startRegionIndex = i;
                break;
            }
        }
    }

    for (int i = static_cast<int>(constantRegions.size()) - 2; i > midRegionIndex; --i) {
        const double length = constantRegions[i + 1].firstBeat - constantRegions[i].firstBeat;
        const int numberOfBeats = static_cast<int>((length / constantRegions[i].beatLength) + 0.5);
        if (numberOfBeats < kMinRegionBeatCount) {
            continue;
        }
        const double thisMin = constantRegions[i].beatLength - ((kMaxSecsPhaseError * sampleRate) / numberOfBeats);
        const double thisMax = constantRegions[i].beatLength + ((kMaxSecsPhaseError * sampleRate) / numberOfBeats);
        if (longestRegionBeatLength > thisMin && longestRegionBeatLength < thisMax) {
            const double newLongestRegionLength =
                    constantRegions[i + 1].firstBeat - constantRegions[startRegionIndex].firstBeat;
            double minBeatLength = std::max(longestRegionBeatLengthMin, thisMin);
            double maxBeatLength = std::min(longestRegionBeatLengthMax, thisMax);
            const int maxNumberOfBeats = static_cast<int>(std::round(newLongestRegionLength / minBeatLength));
            const int minNumberOfBeats = static_cast<int>(std::round(newLongestRegionLength / maxBeatLength));
            if (minNumberOfBeats != maxNumberOfBeats) {
                continue;
            }
            const int n = minNumberOfBeats;
            const double newBeatLength = newLongestRegionLength / n;
            if (newBeatLength > longestRegionBeatLengthMin && newBeatLength < longestRegionBeatLengthMax) {
                longestRegionLength = newLongestRegionLength;
                longestRegionBeatLength = newBeatLength;
                longestRegionNumberOfBeats = n;
                break;
            }
        }
    }

    longestRegionBeatLengthMin = longestRegionBeatLength -
            ((kMaxSecsPhaseError * sampleRate) / longestRegionNumberOfBeats);
    longestRegionBeatLengthMax = longestRegionBeatLength +
            ((kMaxSecsPhaseError * sampleRate) / longestRegionNumberOfBeats);
    const double minRoundBpm = 60.0 * sampleRate / longestRegionBeatLengthMax;
    const double maxRoundBpm = 60.0 * sampleRate / longestRegionBeatLengthMin;
    const double centerBpm = 60.0 * sampleRate / longestRegionBeatLength;
    const double roundBpm = roundBpmWithinRange(minRoundBpm, centerBpm, maxRoundBpm);
    if (!gueltig(roundBpm)) {
        return 0;
    }
    if (pFirstBeat) {
        const double roundedBeatLength = 60.0 * sampleRate / roundBpm;
        *pFirstBeat = std::fmod(constantRegions[startRegionIndex].firstBeat, roundedBeatLength);
    }
    return roundBpm;
}

double adjustPhase(double firstBeat, double bpm, double sampleRate, const std::vector<double>& beats) {
    if (!gueltig(bpm)) {
        return firstBeat;
    }
    const double beatLength = 60 * sampleRate / bpm;
    const double startOffset = std::fmod(firstBeat, beatLength);
    double offsetAdjust = 0;
    double offsetAdjustCount = 0;
    for (double beat : beats) {
        double offset = std::fmod(beat - startOffset, beatLength);
        if (offset > beatLength / 2) {
            offset -= beatLength;
        }
        if (std::fabs(offset) < (kMaxSecsPhaseError * sampleRate)) {
            offsetAdjust += offset;
            offsetAdjustCount++;
        }
    }
    offsetAdjust /= offsetAdjustCount;
    return firstBeat + offsetAdjust;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        std::fprintf(stderr, "Aufruf: zs-analyse ABTASTRATE < stereo-f32le\n");
        return 2;
    }
    const unsigned int rate = static_cast<unsigned int>(std::atoi(argv[1]));
    if (rate < 8000 || rate > 384000) {
        std::fprintf(stderr, "unsinnige Abtastrate\n");
        return 2;
    }
    const double sampleRate = rate;
#ifdef _WIN32
    _setmode(_fileno(stdin), _O_BINARY);    // Windows (Analyse am PC): stdin sonst als Text – Bytes würden verfälscht
#endif

    // Beats (analyzerqueenmarybeats.cpp)
    const int stepSize = static_cast<int>(static_cast<float>(rate) * 0.01161f);
    const int windowSizeBeats = MathUtilities::nextPowerOfTwo(static_cast<int>(rate / 50));
    DFConfig dfc;
    dfc.DFType = DF_COMPLEXSD;
    dfc.stepSize = stepSize;
    dfc.frameLength = windowSizeBeats;
    dfc.dbRise = 3;
    dfc.adaptiveWhitening = false;
    dfc.whiteningRelaxCoeff = -1;
    dfc.whiteningFloor = -1;
    DetectionFunction df(dfc);
    std::vector<double> dfErgebnisse;
    Fenster fBeats;
    fBeats.initialize(windowSizeBeats, stepSize, [&](double* p, size_t) {
        dfErgebnisse.push_back(df.processTimeDomain(p));
        return true;
    });

    // Tonart (analyzerqueenmarykey.cpp)
    GetKeyMode::Config kc(sampleRate, 440);
    GetKeyMode keyMode(kc);
    long long aktuellerFrame = 0;
    int vorige = 0;
    std::vector<std::pair<int, double>> wechsel;
    bool tonartOk = true;
    Fenster fKey;
    fKey.initialize(keyMode.getBlockSize(), keyMode.getHopSize(), [&](double* p, size_t) {
        int k = keyMode.process(p);
        if (k < 1 || k > 24) {
            tonartOk = false;
            return false;
        }
        if (k != vorige) {
            wechsel.push_back({k, static_cast<double>(aktuellerFrame)});
            vorige = k;
        }
        return true;
    });

    // Einlesen in Blöcken wie Mixxx (kAnalysisFramesPerChunk = 4096)
    const size_t kBlock = 4096;
    std::vector<float> block(kBlock * 2);
    long long frames = 0;
    bool keyLaeuft = true;
    for (;;) {
        size_t n = std::fread(block.data(), sizeof(float), block.size(), stdin);
        size_t nFrames = n / 2;
        if (nFrames == 0) {
            break;
        }
        frames += nFrames;
        aktuellerFrame += nFrames;
        fBeats.processStereoSamples(block.data(), nFrames * 2);
        if (keyLaeuft) {
            keyLaeuft = fKey.processStereoSamples(block.data(), nFrames * 2);
        }
        if (n < block.size()) {
            break;
        }
    }

    // Beats auswerten
    fBeats.finalize();
    size_t nonZero = dfErgebnisse.size();
    while (nonZero > 0 && dfErgebnisse[nonZero - 1] <= 0.0) {
        --nonZero;
    }
    size_t required = std::max<size_t>(2, nonZero) - 2;
    std::vector<double> dfv;
    dfv.reserve(required);
    std::vector<int> beatPeriod(required / 128 + 1);
    for (size_t i = 2; i < nonZero; ++i) {
        dfv.push_back(dfErgebnisse[i]);
    }
    double bpm = 0, ersterSchlag = 0;
    if (dfv.size() > 2) {
        TempoTrackV2 tt(static_cast<float>(rate), stepSize);
        tt.calculateBeatPeriod(dfv, beatPeriod);
        std::vector<double> beats;
        tt.calculateBeats(dfv, beatPeriod, beats);
        std::vector<double> positionen;
        for (double b : beats) {
            positionen.push_back(b * stepSize + stepSize / 2);
        }
        std::vector<Abschnitt> regionen = retrieveConstRegions(positionen, sampleRate);
        if (!regionen.empty()) {
            double first = 0;
            bpm = makeConstBpm(regionen, sampleRate, &first);
            if (gueltig(bpm)) {
                first = adjustPhase(first, bpm, sampleRate, positionen);
                ersterSchlag = std::round(first);           // toNearestFrameBoundary
            } else {
                bpm = 0;
            }
        }
    }

    // Tonart auswerten (keyutils.cpp calculateGlobalKey)
    fKey.finalize();
    int tonart = 0;
    if (tonartOk && wechsel.size() == 1) {
        tonart = wechsel[0].first;
    } else if (tonartOk && !wechsel.empty()) {
        std::map<int, double> histogramm;
        for (size_t i = 0; i < wechsel.size(); ++i) {
            const double start = wechsel[i].second;
            const double naechster = (i == wechsel.size() - 1) ? static_cast<double>(frames) : wechsel[i + 1].second;
            histogramm[wechsel[i].first] += naechster - start;
        }
        double maxDelta = 0;
        for (const auto& e : histogramm) {
            if (e.second > maxDelta) {
                tonart = e.first;
                maxDelta = e.second;
            }
        }
    }

    std::printf("{\"frames\": %lld, \"bpm\": %.17g, \"erster_schlag\": %.17g, \"tonart\": %d, \"wechsel\": [",
            frames, bpm, ersterSchlag, tonart);
    for (size_t i = 0; tonartOk && i < wechsel.size(); ++i) {
        std::printf("%s[%d, %lld]", i ? ", " : "", wechsel[i].first,
                static_cast<long long>(std::floor(wechsel[i].second)));
    }
    std::printf("]}\n");
    return 0;
}
