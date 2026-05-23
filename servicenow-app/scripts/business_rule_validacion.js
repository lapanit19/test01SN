// Business Rule: Validación del Formulario de Solicitud
// Tabla: x_snc_form_sol_solicitud | Cuándo: Before Insert, Before Update | Orden: 100

(function executeRule(current, previous) {

    if (gs.nil(current.nombre_solicitante)) {
        current.setAbortAction(true);
        gs.addErrorMessage('El campo "Nombre del Solicitante" es obligatorio.');
        return;
    }
    if (current.nombre_solicitante.toString().trim().length < 3) {
        current.setAbortAction(true);
        gs.addErrorMessage('El "Nombre del Solicitante" debe tener al menos 3 caracteres.');
        return;
    }
    if (gs.nil(current.descripcion)) {
        current.setAbortAction(true);
        gs.addErrorMessage('El campo "Descripción" es obligatorio.');
        return;
    }
    if (current.descripcion.toString().trim().length < 10) {
        current.setAbortAction(true);
        gs.addErrorMessage('La "Descripción" debe tener al menos 10 caracteres.');
        return;
    }
    var nombre = current.nombre_solicitante.toString().trim();
    current.nombre_solicitante = nombre.charAt(0).toUpperCase() + nombre.slice(1);

})(current, previous);
