CREATE TABLE IF NOT EXISTS users (
    userID INTEGER PRIMARY KEY NOT NULL,
    userName TEXT NOT NULL,
    userPassword TEXT NOT NULL,
    accessLevel TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS materials (
    materialID INTEGER PRIMARY KEY AUTOINCREMENT,
    materialName TEXT NOT NULL,
    materialDescription TEXT,
    quantity INTEGER NOT NULL,
    unitPrice REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS materials_log (
    logID INTEGER PRIMARY KEY AUTOINCREMENT,
    materialID INTEGER NOT NULL,
    change INTEGER NOT NULL,
    changeDate TEXT NOT NULL,
    FOREIGN KEY (materialID) REFERENCES materials(materialID)
);

 CREATE TABLE IF NOT EXISTS parts (
    partID INTEGER PRIMARY KEY AUTOINCREMENT,
    partName TEXT NOT NULL,
    partDescription TEXT,
    quantity INTEGER NOT NULL,
    unitPrice REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS parts_log (
    logID INTEGER PRIMARY KEY AUTOINCREMENT,
    partID INTEGER NOT NULL,
    change INTEGER NOT NULL,
    changeDate TEXT NOT NULL,
    FOREIGN KEY (partID) REFERENCES parts(partID)
);

CREATE TABLE IF NOT EXISTS cash_log (
    logID INTEGER PRIMARY KEY AUTOINCREMENT,
    transactionDate TEXT NOT NULL,
    transactionType TEXT NOT NULL,
    amount REAL NOT NULL,
    vatAmount REAL NOT NULL,
    totalAmount REAL NOT NULL,
    paymentType TEXT NOT NULL,
    paymentReference TEXT,
    amountPence INTEGER,
    vatPence INTEGER,
    totalPence INTEGER
);

CREATE TABLE IF NOT EXISTS customers (
    customerID INTEGER PRIMARY KEY AUTOINCREMENT,
    customerName TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS jobs (
    jobID INTEGER PRIMARY KEY AUTOINCREMENT,
    customerName TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('Not Started', 'Ongoing', 'Completed')),
    startDate TEXT NOT NULL CHECK(startDate = 'Pending' OR startDate GLOB '[0-9]*-[0-9]*-[0-9]*'),
    endDate TEXT,
    paymentAmount TEXT NOT NULL CHECK(paymentAmount = 'Pending' OR paymentAmount GLOB '[0-9]*'),
    customerID INTEGER NOT NULL,
    assignedEngineerID INTEGER,
    FOREIGN KEY(customerID) REFERENCES customers(customerID),
    FOREIGN KEY(assignedEngineerID) REFERENCES engineers(engineerID)
);

CREATE TABLE IF NOT EXISTS engineers (
    engineerID INTEGER PRIMARY KEY AUTOINCREMENT,
    engineerName TEXT NOT NULL,
    hourlyRate REAL NOT NULL,
    monthlyPay REAL DEFAULT 0,
    isAvailable BOOLEAN NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS engineer_colors (
    engineerID INTEGER PRIMARY KEY,
    color TEXT NOT NULL,
    FOREIGN KEY (engineerID) REFERENCES engineers(engineerID)
);

CREATE TABLE IF NOT EXISTS vans (
    vanID INTEGER PRIMARY KEY AUTOINCREMENT,
    numberPlate TEXT NOT NULL,
    mileage INTEGER NOT NULL DEFAULT 0,
    assignedEngineerID INTEGER,
    FOREIGN KEY (assignedEngineerID) REFERENCES engineers(engineerID)
);

CREATE TABLE IF NOT EXISTS timetable (
    shiftID INTEGER PRIMARY KEY AUTOINCREMENT,
    engineerID INTEGER NOT NULL,
    shiftDate TEXT NOT NULL,
    shiftTime TEXT NOT NULL,
    dayOfWeek TEXT NOT NULL,
    location TEXT NOT NULL,
    FOREIGN KEY (engineerID) REFERENCES engineers(engineerID)
);
