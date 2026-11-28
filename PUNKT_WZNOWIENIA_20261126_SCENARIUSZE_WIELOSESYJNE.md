# Punkt wznowienia — trwałe scenariusze wielosesyjne

Data zapisu: 26 listopada 2026, po zamknięciu GPW i rynku USA.

## Stan produkcji

- Produkcja: `/home/ubuntu/ki2` na VPS `vps-ae7e6917`.
- Usługa `ki2.service` jest aktywna.
- Panel i skaner uruchomiły się poprawnie po ostatnim restarcie.
- Po restarcie nie wykryto `Traceback`, wyjątków ani błędów uruchomienia.
- Pliki wdrożonej matrycy należą do `ubuntu:ubuntu`.
- Istniejące obserwacje, świece, oceny AI, portfel i historia Telegrama zostały zachowane.

## Obowiązująca zasada wykrywania

- GPW: cena poniżej 10 PLN i wzrost co najmniej 5% względem potwierdzonego zamknięcia poprzedniej sesji.
- USA: cena poniżej 1 USD i wzrost co najmniej 5% względem potwierdzonego zamknięcia poprzedniej sesji.
- Próg 5% rozpoczyna trwały scenariusz i pierwszą pełną ocenę AI. Nie jest celem ani limitem dalszego ruchu.
- Po rozpoczęciu scenariusza przekroczenie 10 PLN albo 1 USD niczego nie resetuje.
- Scenariusz zachowuje stałą cenę bazową, własny identyfikator i historię przez kolejne sesje.
- Dzienna cena odniesienia jest osobnym faktem i nie zastępuje ceny początku scenariusza.
- Trzecia zamknięta sesja powoduje aktualizację AI, a nie pierwszą analizę.
- Brak wyższego oporu, wypadnięcie z rankingu, limit AI i błąd AI nie usuwają scenariusza.
- Śródsesyjny spadek nie zamyka scenariusza. Zamknięcie wymaga zamkniętej sesji poniżej zapisanego poziomu zanegowania.

## Nowe tabele

- `market_scenarios`
- `scenario_session_confirmations`
- `scenario_daily_reference_state`
- `scenario_events`
- `scenario_ai_milestones`

Nowe tabele są dopisywane obok dotychczasowej historii. Nie zastępują dawnych tabel.

## Przypadek kontrolny SZR.WA

- Początek scenariusza według zapisanych danych: 3 listopada 2026.
- Stała cena bazowa: około 0,0460 PLN.
- Pierwsza cena wykrycia: około 0,0505 PLN.
- Zapisany poziom wybicia: około 0,0495 PLN.
- Ostatnia zapisana cena: około 0,3000 PLN.
- Ruch od stałej ceny bazowej: około +552,17%.
- Potwierdzone zamknięte sesje: 14.
- Stan: scenariusz aktywny, historyczny przegląd wymagany.
- Rekonstrukcja SZR.WA nie wykonała AI, Tavily ani Telegrama.

## Audyt całej zapisanej historii

- Przeanalizowano 373 spółki.
- Baza zawierała 272 023 obserwacje i 96 046 świec dziennych.
- Plan rekonstrukcji znalazł 910 historycznych epizodów.
- 639 epizodów sklasyfikowano jako zakończone.
- 271 epizodów sklasyfikowano jako otwarte.
- 170 otwartych epizodów ma co najmniej trzy potwierdzone sesje.
- 33 spółki nie miały wystarczającego zapisanego początku.
- Masowa rekonstrukcja 271 otwartych scenariuszy nie została zastosowana, aby nie zapełnić panelu niezweryfikowanymi historycznymi pozycjami.
- Do nowych tabel dopisano wyłącznie niezależnie zweryfikowany scenariusz SZR.WA.

## Testy

- Lokalnie po korekcie progu GPW/USA: 86 testów zakończonych powodzeniem.
- Na VPS: 10 testów matrycy zakończonych powodzeniem.
- Test kontrolny GPW potwierdza, że cena bazowa 5 PLN przy +4,98% nie rozpoczyna scenariusza, a przy dokładnie +5,00% rozpoczyna scenariusz i natychmiast wymaga AI.

## Język programu

- Wszystkie treści widoczne dla użytkownika mają być po polsku: panel, kafelki, tabele, przyciski, diagnostyka, Telegram i opisy AI.
- Angielskie identyfikatory mogą istnieć wyłącznie wewnątrz bazy i kodu; interfejs musi je tłumaczyć na język polski.

## Kontrola podczas następnej aktywnej sesji

1. Sprawdzić pierwszy prawdziwy ruch co najmniej 5% dla spółki GPW poniżej 10 PLN albo USA poniżej 1 USD.
2. Potwierdzić utworzenie jednego scenariusza z niezmiennym identyfikatorem i stałą ceną bazową.
3. Potwierdzić natychmiastowe utworzenie pełnego zadania AI, bez czekania na trzy sesje.
4. Sprawdzić, że kolejne odczyty tej samej sesji nie tworzą duplikatów.
5. Sprawdzić widoczność spółki w obserwowanych okazjach przed awansem do TOP 5 lub Dużego potencjału.
6. Potwierdzić, że Telegram nie wysyła zwykłej obserwacji technicznej jako potwierdzonej dużej okazji.
7. Sprawdzić, że wszystkie teksty widoczne w panelu są po polsku.
8. Nie uruchamiać masowej rekonstrukcji pozostałych 271 otwartych przypadków bez osobnego przeglądu i decyzji.

## Kopia kodu na VPS

Kopia sprzed głównego wdrożenia:

`/home/ubuntu/ki2/backup-persistent-scenarios-20261126T192706336223Z`

## Stan repozytorium

- Gałąź robocza: `codex/persistent-multisession-scenarios`.
- Zmiany są zapisane lokalnie w plikach projektu i wdrożone na VPS.
- Nie wykonano jeszcze końcowego commita ani push dla tej przebudowy.
