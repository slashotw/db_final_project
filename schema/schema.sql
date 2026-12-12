-- =============================================================================
-- Mini THSR 高鐵訂票系統：資料表結構（MySQL 8.4 / InnoDB）
--
-- 服務啟動時由 backend/db_init.py 執行本檔。
-- 所有表都用 CREATE TABLE IF NOT EXISTS，重複執行不會出錯。
--
-- 注意：db_init.py 以「分號」切開每一句 SQL，
--       所以註解裡請不要寫分號，以免被切錯。
--
-- 表之間的關係（詳見期中報告 ERD）：
--   users 1:N bookings
--   trains 1:N train_stops、train_service_days、train_runs、seats
--   stations 1:N train_stops            → trains 與 stations 為 N:M
--   train_runs 1:N bookings
--   bookings 1:N tickets、seats 1:N tickets → bookings 與 seats 為 N:M
-- =============================================================================


-- 使用者：由 users.csv 匯入
CREATE TABLE IF NOT EXISTS users (
    user_id VARCHAR(20) PRIMARY KEY,
    name    VARCHAR(50) NOT NULL,
    phone   VARCHAR(20),
    CONSTRAINT chk_users_name CHECK (TRIM(name) <> '')
) ENGINE = InnoDB;


-- 車站：由 stations.csv 匯入，seq 是南下方向的順序（1 = 最北邊）
CREATE TABLE IF NOT EXISTS stations (
    station_id VARCHAR(10) PRIMARY KEY,
    name       VARCHAR(50) NOT NULL,
    seq        INT         NOT NULL,
    CONSTRAINT uq_stations_seq UNIQUE (seq),
    CONSTRAINT chk_stations_seq CHECK (seq >= 1)
) ENGINE = InnoDB;


-- 車次：一個車次固定不變的屬性
-- train_no 用字串存，才能保留開頭的 0（例如 0601）
CREATE TABLE IF NOT EXISTS trains (
    train_no  VARCHAR(10) PRIMARY KEY,
    direction CHAR(1)     NOT NULL,          -- S = 南下，N = 北上
    car_count INT         NOT NULL,          -- 車廂節數
    CONSTRAINT chk_trains_direction CHECK (direction IN ('S', 'N')),
    CONSTRAINT chk_trains_car_count CHECK (car_count >= 1)
) ENGINE = InnoDB;


-- 車次行駛日：把 timetable.csv 的 days（例如 12345）拆成一天一列
-- weekday：1 = 週一 ... 7 = 週日（與 CSV 相同，也與 Python 的 isoweekday() 相同）
CREATE TABLE IF NOT EXISTS train_service_days (
    train_no VARCHAR(10) NOT NULL,
    weekday  TINYINT     NOT NULL,
    PRIMARY KEY (train_no, weekday),
    CONSTRAINT chk_service_days_weekday CHECK (weekday BETWEEN 1 AND 7),
    CONSTRAINT fk_service_days_train FOREIGN KEY (train_no) REFERENCES trains (train_no)
) ENGINE = InnoDB;


-- 停靠站：車次在某站停一次就是一列（車次與車站 N:M 的關聯表）
-- stop_seq：依「行駛方向」的停靠順序，從 1 起算
--           乘車區間就用 stop_seq 表示，南下、北上都一樣好比較
-- stop_time：該站發車時刻，終點站為抵達時刻
CREATE TABLE IF NOT EXISTS train_stops (
    train_no   VARCHAR(10) NOT NULL,
    stop_seq   INT         NOT NULL,
    station_id VARCHAR(10) NOT NULL,
    stop_time  TIME        NOT NULL,
    PRIMARY KEY (train_no, stop_seq),
    -- 同一車次不會停同一站兩次，也讓「用站名找停靠序號」很快
    CONSTRAINT uq_train_stops_station UNIQUE (train_no, station_id),
    -- 查車次（GET /schedules）時，會用車站找「哪些車次有停這站」
    INDEX idx_train_stops_station (station_id),
    CONSTRAINT chk_train_stops_seq CHECK (stop_seq >= 1),
    CONSTRAINT fk_train_stops_train   FOREIGN KEY (train_no)   REFERENCES trains (train_no),
    CONSTRAINT fk_train_stops_station FOREIGN KEY (station_id) REFERENCES stations (station_id)
) ENGINE = InnoDB;


-- 班次：某車次在某一天實際有開
-- 由 db_init.py 依「營運期間 × 行駛日」產生
-- 用途：(1) 查不到這一列，代表當天不開 → 404
--       (2) 訂票時用 SELECT ... FOR UPDATE 鎖住這一列，讓同班次的訂票排隊執行（防超賣）
CREATE TABLE IF NOT EXISTS train_runs (
    train_no    VARCHAR(10) NOT NULL,
    travel_date DATE        NOT NULL,
    PRIMARY KEY (train_no, travel_date),
    -- 查車次時用日期找當天有開的班次
    INDEX idx_train_runs_date (travel_date),
    CONSTRAINT fk_train_runs_train FOREIGN KEY (train_no) REFERENCES trains (train_no)
) ENGINE = InnoDB;


-- 座位字母：A ~ E 的性質
-- seat_type：window 靠窗、middle 中間、aisle 靠走道
-- col_pos：座位由左到右的位置，判斷「連號」用（C=3、D=4 視為相鄰，走道不算間隔）
CREATE TABLE IF NOT EXISTS seat_letters (
    letter    CHAR(1)     PRIMARY KEY,
    seat_type VARCHAR(10) NOT NULL,
    col_pos   TINYINT     NOT NULL,
    CONSTRAINT uq_seat_letters_pos UNIQUE (col_pos),
    CONSTRAINT chk_seat_letters_type CHECK (seat_type IN ('window', 'middle', 'aisle')),
    CONSTRAINT chk_seat_letters_pos  CHECK (col_pos BETWEEN 1 AND 5)
) ENGINE = InnoDB;

-- 座位字母是規格固定的規則（不是 CSV 資料），所以直接寫在 schema 裡
-- INSERT IGNORE：已經有資料時就略過，重複執行不會出錯
INSERT IGNORE INTO seat_letters (letter, seat_type, col_pos) VALUES
    ('A', 'window', 1),
    ('B', 'middle', 2),
    ('C', 'aisle',  3),
    ('D', 'aisle',  4),
    ('E', 'window', 5);


-- 座位：車上每一個實體座位
-- 由 db_init.py 依 trains.car_count 產生：每節車廂 4 排 × 5 個字母 = 20 席
CREATE TABLE IF NOT EXISTS seats (
    train_no    VARCHAR(10) NOT NULL,
    car_no      INT         NOT NULL,
    row_no      TINYINT     NOT NULL,
    seat_letter CHAR(1)     NOT NULL,
    PRIMARY KEY (train_no, car_no, row_no, seat_letter),
    CONSTRAINT chk_seats_car CHECK (car_no >= 1),
    CONSTRAINT chk_seats_row CHECK (row_no BETWEEN 1 AND 4),
    CONSTRAINT fk_seats_train  FOREIGN KEY (train_no)    REFERENCES trains (train_no),
    CONSTRAINT fk_seats_letter FOREIGN KEY (seat_letter) REFERENCES seat_letters (letter)
) ENGINE = InnoDB;


-- 訂單：使用者的一次訂票（1 ~ 5 張票）
-- 乘車區間用停靠序號表示，是「半開區間」[from_seq, to_seq)
--   兩張票區間重疊  ⇔  a.from_seq < b.to_seq AND b.from_seq < a.to_seq
--   所以臺北→臺中 與 臺中→左營 只是相接，不算重疊
-- 取消訂單只改 status，不刪資料（保留歷史查詢）
CREATE TABLE IF NOT EXISTS bookings (
    booking_id   BIGINT      NOT NULL AUTO_INCREMENT PRIMARY KEY,
    user_id      VARCHAR(20) NOT NULL,
    train_no     VARCHAR(10) NOT NULL,
    travel_date  DATE        NOT NULL,
    from_seq     INT         NOT NULL,
    to_seq       INT         NOT NULL,
    seat_count   TINYINT     NOT NULL,
    preference   VARCHAR(10) NULL,           -- window / aisle / NULL（只限 1 張）
    adjacent     BOOLEAN     NOT NULL DEFAULT FALSE,  -- 要求連號（只限 2 張以上）
    status       VARCHAR(10) NOT NULL DEFAULT 'confirmed',
    created_at   DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cancelled_at DATETIME    NULL,

    -- 讓 tickets 可以用 (booking_id, train_no) 當外鍵，保證車票與訂單是同一班車
    CONSTRAINT uq_bookings_id_train UNIQUE (booking_id, train_no),

    -- 查某班次已賣出的座位（訂票、查空位、查車次都會用到）
    INDEX idx_bookings_run_status (train_no, travel_date, status),
    -- 查某使用者的所有訂單（GET /bookings）
    INDEX idx_bookings_user (user_id),

    CONSTRAINT chk_bookings_range      CHECK (from_seq < to_seq),
    CONSTRAINT chk_bookings_seat_count CHECK (seat_count BETWEEN 1 AND 5),
    CONSTRAINT chk_bookings_preference CHECK (preference IS NULL OR preference IN ('window', 'aisle')),
    CONSTRAINT chk_bookings_pref_single CHECK (preference IS NULL OR seat_count = 1),
    CONSTRAINT chk_bookings_adj_multi   CHECK (adjacent = FALSE OR seat_count >= 2),
    CONSTRAINT chk_bookings_status     CHECK (status IN ('confirmed', 'cancelled')),
    CONSTRAINT chk_bookings_cancelled  CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL)),

    CONSTRAINT fk_bookings_user FOREIGN KEY (user_id) REFERENCES users (user_id),
    -- 當天必須有開這班車
    CONSTRAINT fk_bookings_run  FOREIGN KEY (train_no, travel_date)
        REFERENCES train_runs (train_no, travel_date),
    -- 起站、迄站必須是這班車的停靠站
    CONSTRAINT fk_bookings_from FOREIGN KEY (train_no, from_seq)
        REFERENCES train_stops (train_no, stop_seq),
    CONSTRAINT fk_bookings_to   FOREIGN KEY (train_no, to_seq)
        REFERENCES train_stops (train_no, stop_seq)
) ENGINE = InnoDB;


-- 車票：一張票對應一個座位
-- train_no 是「刻意保留的冗餘」：外鍵只能參照同一張表的欄位，
-- tickets 要帶 train_no 才能用複合外鍵確認「這個座位真的在這班車上」。
-- 再用 (booking_id, train_no) 參照 bookings，保證這份複本一定等於訂單的車次。
CREATE TABLE IF NOT EXISTS tickets (
    booking_id  BIGINT      NOT NULL,
    train_no    VARCHAR(10) NOT NULL,
    car_no      INT         NOT NULL,
    row_no      TINYINT     NOT NULL,
    seat_letter CHAR(1)     NOT NULL,
    PRIMARY KEY (booking_id, car_no, row_no, seat_letter),
    CONSTRAINT fk_tickets_booking FOREIGN KEY (booking_id, train_no)
        REFERENCES bookings (booking_id, train_no),
    CONSTRAINT fk_tickets_seat FOREIGN KEY (train_no, car_no, row_no, seat_letter)
        REFERENCES seats (train_no, car_no, row_no, seat_letter)
) ENGINE = InnoDB;
-- fk_tickets_seat 會自動建立索引 (train_no, car_no, row_no, seat_letter)，
-- 查「某個座位被哪些車票占用」時會用到
