document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("form[data-attente]").forEach(function (formulaire) {
        const bouton = formulaire.querySelector("[data-attente-bouton]");
        if (!bouton) {
            return;
        }

        formulaire.addEventListener("submit", function (evenement) {
            if (formulaire.dataset.envoiEnCours === "true") {
                evenement.preventDefault();
                return;
            }

            formulaire.dataset.envoiEnCours = "true";
            bouton.disabled = true;
            bouton.textContent = "Calcul en cours…";
        });
    });
});