# Punkt wznowienia — poniedziałek 30 listopada 2026

W poniedziałek wykonać wyłącznie audyt odczytowy działającego KI na VPS. Nie zmieniać kodu, nie uruchamiać płatnych testów OpenAI/Tavily i nie wysyłać testowego Telegrama.

## Zakres kontroli

1. Portfel pokazuje zakres 52 tygodni z zapisanej historii dziennej, gdy metadane bieżącego odczytu Yahoo nie zawierają zakresu.
2. Widok poprawnie rozróżnia „pełne 52 tygodnie” od „zakresu dostępnej historii”.
3. Widoczna jest liczba wykorzystanych zamkniętych sesji oraz data ostatniej sesji.
4. Rzeczywisty wspólny limit AI wynosi 100 na dobę UTC: 48 GPW, 48 USA/Nasdaq i 4 chronione dla portfela.
5. Pierwszy istotny ruch uruchamia pełną ocenę AI natychmiast, przy zerowej liczbie późniejszych potwierdzonych sesji. Trzecia sesja jest tylko późniejszym kamieniem milowym aktualizacji.
6. Jedna zakończona wspólna ocena AI jest obowiązkowo przekazana do każdej właściwej grupy: TOP 5, obserwowane wzrosty, Duży potencjał i portfel — bez nowego płatnego wywołania.
7. Sprawdzić stan `ki2.service`, log panelu, log skanera, heartbeaty oraz zadania `FAILED`, `REVIEW_REQUIRED`, `DEFERRED_BUDGET`, `QUEUED` i `RUNNING`.
8. Sprawdzić, czy nie powstała pętla powtarzających się zadań dla tego samego tickera, scenariusza i fingerprintu.

## Oczekiwany raport

Dla każdego punktu podać: wynik `DZIAŁA` / `NIE DZIAŁA` / `BRAK DANYCH DO POTWIERDZENIA`, dowód z bazy lub logu oraz dokładną przyczynę ewentualnego problemu. Nie wdrażać poprawek w ramach tego audytu.
