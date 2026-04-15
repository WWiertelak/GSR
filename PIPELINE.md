# Pipeline analizy sygnału GSR — opis techniczny

## Wprowadzenie

Pipeline przetwarza dane elektrodermalne (GSR, Galvanic Skin Response) z jednego lub wielu zestawów pomiarowych (do 7 równoległych datasetu) i produkuje segmentację czasową sygnału wraz z diagnostyką. Dane wejściowe to pliki CSV z urządzenia eSense. Całość sterowana jest obiektem konfiguracyjnym `PipelineConfig`, który pozwala dostosować każdy etap.

Implementacja: `app/backend/app/pipeline.py`, funkcja główna `run_pipeline`.

---

## Etap 1 — Wczytywanie i parsowanie danych wejściowych

Każdy dataset identyfikowany jest aliasem (nazwą logiczną). Dla każdego aliasu pipeline wczytuje odpowiadający mu plik CSV w formacie eSense. Parser waliduje strukturę pliku i zwraca ramkę danych z kolumnami: czas absolutny (timestamp) i wartość przewodnictwa skóry w mikrosiemensach. Błędy parsowania przerywają przetwarzanie dla całego projektu.

---

## Etap 2 — Synchronizacja czasowa

Aby móc porównywać sygnały z różnych urządzeń, pipeline wyznacza wspólne okno czasowe. Okno definiowane jest jako:

- **początek** — najpóźniejszy spośród wszystkich pierwszych próbek (maksimum z minimów),
- **koniec** — najwcześniejszy spośród wszystkich ostatnich próbek (minimum z maksimów).

Jeżeli datasety nie nachodzą na siebie w czasie, pipeline zwraca błąd. Po synchronizacji każdy dataset jest przycinany do wspólnego okna, a czas przeliczany jest na czas relatywny wyrażony w minutach od pierwszej zsynchronizowanej próbki.

---

## Etap 3 — Detekcja i usuwanie artefaktów

Na każdym datasecie niezależnie wykonywana jest wielokryterialna detekcja artefaktów. Pipeline sprawdza cztery rodzaje anomalii, każdy z nich może być włączony lub wyłączony w konfiguracji:

- **Zakres fizjologiczny** — próbki poniżej 0,5 µS lub powyżej 20,0 µS są uznawane za niemożliwe fizjologicznie.
- **Z-score** — próbki o odchyleniu od średniej większym niż 3,5 odchylenia standardowego.
- **Detekcja skoków** — próbki, w których różnica między kolejnymi wartościami przekracza wartość progową wyznaczoną jako średnia różnic plus 3,5-krotność odchylenia standardowego różnic.
- **Reguła IQR** — próbki poza przedziałem wyznaczonym przez kwartyle Q1 i Q3 z czynnikiem 1,5.

Próbki oznaczone jako artefakty są zastępowane wartościami NaN, a następnie odtwarzane metodą interpolacji liniowej. Jeżeli interpolacja jest niemożliwa (np. artefakt na początku lub końcu), stosowane jest uzupełnienie propagacją wartości brzegowych (forward/backward fill), a jako ostateczność — mediana sygnału.

---

## Etap 4 — Filtracja sygnału

Po usunięciu artefaktów sygnał może być opcjonalnie poddany dwóm filtracji:

- **Filtr Butterwortha** — dolnoprzepustowy filtr 4. rzędu z częstotliwością odcięcia 0,05 Hz przy nominalnej częstotliwości próbkowania 5 Hz. Stosowany dwukierunkowo (zero-phase), co eliminuje przesunięcie fazowe. Aktywowany wyłącznie dla sygnałów o dostatecznej długości.
- **Filtr medianowy** — opcjonalny, z konfigurowalnym rozmiarem okna. Efektywnie usuwa impulsowe zakłócenia.

---

## Etap 5 — Przycinanie do okna analizy

Użytkownik może zdefiniować dodatkowe okno czasowe (w minutach) nałożone na już zsynchronizowany sygnał. Próbki poza tym oknem są odrzucane. Ten etap nie wlicza się do liczby odrzuconych artefaktów, lecz raportowany jest osobno jako `outside_time_window_points`.

---

## Etap 6 — Skalowanie amplitudy

Jeśli skalowanie jest włączone, każdy dataset jest niezależnie skalowany metodą Min-Max do zakresu [0, 1]. Operacja ta pozwala porównywać sygnały o różnych bezwzględnych poziomach przewodnictwa, szczególnie istotne przy pracy z wieloma uczestnikami jednocześnie.

---

## Etap 7 — Scalanie datasetu wieloosobowego

Wszystkie datasety są łączone w jedną wspólną ramkę danych na podstawie czasu relatywnego. Scalanie odbywa się metodą `merge_asof` — dla każdej próbki z datasetu referencyjnego wyszukiwana jest najbliższa w czasie próbka z każdego kolejnego datasetu. Tolerancja dopasowania jest dynamicznie wyznaczana na podstawie estymowanego kroku czasowego próbkowania każdego datasetu (mediana różnic między kolejnymi próbkami). Próbki bez odpowiednika w granicach tolerancji są odrzucane.

---

## Etap 8 — Downsampling (redukcja próbek)

Scalona ramka danych jest redukowana w celu zmniejszenia obciążenia obliczeniowego segmentacji. Pipeline obsługuje dwa tryby:

- **Tryb interwałowy** (domyślny) — dane są grupowane w przedziały czasowe o zadanej długości (w sekundach), a wartość sygnału w każdym przedziale jest uśredniana. Zapewnia równomierne rozmieszczenie punktów w czasie.
- **Tryb czynnikowy** (tryb legacy) — co n-ta próbka jest zatrzymywana. Stosowany tylko gdy konfiguracja nie zawiera parametru interwałowego.

Wynikowy ekwiwalentny czynnik redukcji jest raportowany i używany dalej do przeliczania szerokości okna segmentacji.

---

## Etap 9 — Krzywa intensywności zmian (Change Intensity Curve)

Dla każdego datasetu z osobna wyznaczana jest krzywa opisująca, jak bardzo sygnał zmienia swój charakter w okolicach każdego punktu w czasie. Dla każdej próbki porównywane są:

- średnia i odchylenie standardowe w lewym oknie (próbki poprzedzające),
- średnia i odchylenie standardowe w prawym oknie (próbki następujące).

Intensywność zmiany w danym punkcie to suma bezwzględnej różnicy średnich i połowy bezwzględnej różnicy odchyleń standardowych. Wynikowa krzywa jest normalizowana do 95. percentyla, a następnie wygładzana filtrem Gaussa, którego szerokość zależy od skonfigurowanej szerokości segmentu.

---

## Etap 10 — Detekcja punktów granicznych segmentacji (per alias)

Dla każdego datasetu sygnał po downsamplingu poddawany jest analizie algorytmem `ruptures` w wariancie Window z kosztem RBF (Radial Basis Function). Algorytm testuje kolejne liczby punktów granicznych k od 1 do 20 i dla każdej wartości oblicza:

- **koszt** — całkowita wartość funkcji kosztu modelu,
- **BIC** — kryterium informacyjne Bayesa, penalizujące nadmierną liczbę segmentów.

Optymalna liczba segmentów jest wybierana metodą łokcia (elbow) na krzywej kosztów lub minimalizacją BIC. Użytkownik może też ręcznie narzucić liczbę punktów granicznych dla dowolnego aliasu lub globalnie. Wynikiem są indeksy punktów granicznych w zdecymowanym sygnale.

---

## Etap 11 — Krzywa konsensusu i detekcja szczytów

Krzywa konsensusu powstaje przez wzięcie elementowe maksimum ze wszystkich krzywych intensywności zmian poszczególnych aliasów. Reprezentuje ona momenty, w których przynajmniej jeden z uczestników wykazuje gwałtowną zmianę charakteru sygnału. Krzywa konsensusu jest ponownie wygładzana filtrem Gaussa.

Na krzywej konsensusu wykonywana jest detekcja szczytów z uwzględnieniem:

- minimalnej odległości między szczytami (wynikającej z szerokości segmentu),
- minimalnej wysokości szczytu (60. percentyl krzywej),
- minimalnej prominencji szczytu (35% wartości 75. percentyla).

Szczyty te nie definiują bezpośrednio granic segmentów, lecz służą jako kontekst diagnostyczny do oceny jakości każdego punktu granicznego.

---

## Etap 12 — Klastrowanie punktów granicznych

Punkty graniczne ze wszystkich aliasów są łączone w klastry. Dwa punkty należą do tego samego klastra, jeśli ich odległość w czasie nie przekracza skonfigurowanej tolerancji (domyślnie równej szerokości segmentu). Dla każdego klastra wyznaczane są:

- środek ciężkości (indeks granicy),
- lista aliasów, dla których granica została wykryta,
- wskaźnik wsparcia (support) — odsetek aliasów potwierdzających tę granicę.

---

## Etap 13 — Filtrowanie klastrów

Klastry graniczne są następnie filtrowane według kryterium minimalnej odległości między granicami. Granice zbyt bliskie poprzedniej granicy lub skrajom sygnału są odrzucane, aby zapewnić, że każdy segment ma minimalną użyteczną długość.

---

## Etap 14 — Klasyfikacja jakości granic

Dla każdego akceptowanego klastra granicznego wyznaczana jest ocena jakości na trzech poziomach:

- **strong_shared** — granica potwierdzona przez co najmniej 2 aliasy z wskaźnikiem wsparcia ≥ 0,66,
- **moderate_shared** — granica potwierdzona przez 2 lub więcej aliasów albo o wsparciu ≥ 0,5 lub lokalnym Z-score ≥ 0,5,
- **weak_or_individual** — granica wykryta tylko dla jednego datasetu bez silnego sygnału na krzywej konsensusu.

Do każdej granicy dołączane są dodatkowe informacje diagnostyczne: lokalny Z-score na krzywej konsensusu, indeksy i wartości najbliższych szczytów po lewej i prawej stronie, głębokości dolin po obu stronach granicy.

---

## Etap 15 — Budowanie segmentów

Na podstawie zaakceptowanych granic pipeline tworzy listę segmentów. Każdy segment opisany jest:

- numerem porządkowym,
- znacznikiem czasowym początku i końca (jako timestamp z danych),
- czasem relatywnym początku i końca (w minutach),
- indeksami próbek w zdecymowanej ramce danych,
- przypisaną metadaną jakości granicy zamykającej segment.

---

## Analizy post-pipeline

Na podstawie wyniku pipeline'u dostępne są trzy niezależne obliczenia:

- **Korelacje** — macierz korelacji Spearmana między wszystkimi aliasami, zarówno globalna (całość nagrania) jak i osobna dla każdego segmentu.
- **Trendy** — współczynnik nachylenia regresji liniowej sygnału w każdym segmencie dla każdego aliasu (kierunek i tempo zmiany pobudzenia).
- **Eksport statystyk** — dla wybranych segmentów i aliasów: count, mean, std, min, Q1, mediana, Q3, max — gotowe wiersze do eksportu CSV lub bazy danych.

---

## Stany pośrednie przechowywane w wyniku

Pipeline raportuje stan danych na każdym etapie przetwarzania:

| Stan | Opis |
|---|---|
| `raw` | Dane bezpośrednio po parsowaniu |
| `synced` | Po synchronizacji do wspólnego okna czasowego |
| `clean` | Po usunięciu artefaktów i filtracji |
| `scaled` | Po opcjonalnym skalowaniu i przycięciu do okna analizy |
| `merged_scaled` | Scalona ramka z pełną rozdzielczością |
| `merged_decimated` | Po downsamplingu — podstawa dla segmentacji |
