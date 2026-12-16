CREATE TABLE Cliente (
    IDCliente INT PRIMARY KEY,
    DNI TEXT,
    Nombres TEXT,
    Apellidos TEXT,
    Correo TEXT,
    Password TEXT,
    TelefonoMovil TEXT,
    Direccion TEXT
);

CREATE TABLE Veterinario (
    IDVeterinario INT PRIMARY KEY,
    NombreCompleto TEXT,
    TelefonoContacto TEXT
);

CREATE TABLE Especialidad (
    IDEspecialidad INT PRIMARY KEY,
    NombreEspecialidad TEXT
);

CREATE TABLE Sexo (
    IDSexo INT PRIMARY KEY,
    Descripcion TEXT
);

CREATE TABLE TipoMascota (
    IDTipoMascota INT PRIMARY KEY,
    Descripcion TEXT
);

CREATE TABLE MotivoTurno (
    IDMotivo INT PRIMARY KEY,
    Descripcion TEXT
);

CREATE TABLE Veterinario_Especialidad (
    IDVeterinario INT,
    IDEspecialidad INT,
    PRIMARY KEY (IDVeterinario, IDEspecialidad),
    FOREIGN KEY (IDVeterinario) REFERENCES Veterinario(IDVeterinario),
    FOREIGN KEY (IDEspecialidad) REFERENCES Especialidad(IDEspecialidad)
);

CREATE TABLE Mascota (
    IDMascota INT PRIMARY KEY,
    IDCliente INT,
    IDTipoMascota INT,
    IDSexo INT,
    Nombre TEXT,
    FechaNacimiento DATE,
    Raza TEXT,
    Peso_Actual FLOAT,
    Descripcion TEXT,
    FOREIGN KEY (IDCliente) REFERENCES Cliente(IDCliente),
    FOREIGN KEY (IDTipoMascota) REFERENCES TipoMascota(IDTipoMascota),
    FOREIGN KEY (IDSexo) REFERENCES Sexo(IDSexo)
);

CREATE TABLE Consulta (
    IDConsulta INT PRIMARY KEY,
    IDMascota INT,
    IDVeterinario INT,
    Fecha DATE,
    Sintomas TEXT,
    Diagnostico TEXT,
    FOREIGN KEY (IDMascota) REFERENCES Mascota(IDMascota),
    FOREIGN KEY (IDVeterinario) REFERENCES Veterinario(IDVeterinario)
);

CREATE TABLE Estudio_Clinico (
    IDEstudio INT PRIMARY KEY,
    IDConsulta INT,
    TipoEstudio TEXT,
    FechaProgramada DATE,
    Resultado TEXT,
    Estado TEXT, ImagenEstudio TEXT,
    FOREIGN KEY (IDConsulta) REFERENCES Consulta(IDConsulta)
);

CREATE TABLE Medicacion_Activa (
    IDMedicacion INT PRIMARY KEY,
    IDMascota INT,
    IDConsulta INT,
    NombreMedicina TEXT,
    Dosis TEXT,
    Frecuencia TEXT,
    Duracion TEXT,
    FOREIGN KEY (IDMascota) REFERENCES Mascota(IDMascota),
    FOREIGN KEY (IDConsulta) REFERENCES Consulta(IDConsulta)
);

CREATE TABLE Seguimiento_Peso (
    IDPeso INT PRIMARY KEY,
    IDMascota INT,
    Fecha DATE,
    Peso_KG FLOAT,
    Notas_Dieta TEXT,
    FOREIGN KEY (IDMascota) REFERENCES Mascota(IDMascota)
);

CREATE TABLE Turno (
    IDTurno INT PRIMARY KEY,
    IDMascota INT,
    IDVeterinario INT,
    Fecha DATE,
    Hora TEXT,
    Motivo TEXT,
    Estado TEXT,
    FOREIGN KEY (IDMascota) REFERENCES Mascota(IDMascota),
    FOREIGN KEY (IDVeterinario) REFERENCES Veterinario(IDVeterinario)
);

CREATE TABLE Turno_Motivo (
    IDTurno INT,
    IDMotivo INT,
    PRIMARY KEY (IDTurno, IDMotivo),
    FOREIGN KEY (IDTurno) REFERENCES Turno(IDTurno),
    FOREIGN KEY (IDMotivo) REFERENCES MotivoTurno(IDMotivo)
);

CREATE TABLE Vacunacion (
    IDVacunacion INT PRIMARY KEY,
    IDMascota INT,
    IDVeterinario INT,
    Fecha DATE,
    NombreVacuna TEXT,
    FOREIGN KEY (IDMascota) REFERENCES Mascota(IDMascota),
    FOREIGN KEY (IDVeterinario) REFERENCES Veterinario(IDVeterinario)
);

CREATE TABLE Recordatorio (
    IDRecordatorio INT PRIMARY KEY,
    IDMascota INT,
    IDMedicacion INT,
    IDEstudio INT,
    IDTurno INT,
    Tipo TEXT,
    FechaHora TEXT,
    Estado TEXT, Notificado INT DEFAULT 0,
    FOREIGN KEY (IDMascota) REFERENCES Mascota(IDMascota),
    FOREIGN KEY (IDMedicacion) REFERENCES Medicacion_Activa(IDMedicacion),
    FOREIGN KEY (IDEstudio) REFERENCES Estudio_Clinico(IDEstudio),
    FOREIGN KEY (IDTurno) REFERENCES Turno(IDTurno)
);

CREATE TABLE Auditoria (
    IDAuditoria SERIAL PRIMARY KEY ,
    NombreTabla TEXT NOT NULL,
    IDRegistro INT NOT NULL,
    Accion TEXT NOT NULL,
    Usuario TEXT DEFAULT 'Sistema/Web',
    ValoresAnteriores TEXT,
    ValoresNuevos TEXT,
    FechaHora TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

