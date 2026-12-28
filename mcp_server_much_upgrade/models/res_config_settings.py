from odoo import api, fields, models

from .mcp_enabled_model import PARAM_PREFIX, RECONCILE_COMPANIES_KEY

# Champ du formulaire -> clé du paramètre système (préfixe du module)
UPGRADE_PARAMS = {
    "mcp_allow_oauth_dcr": "allow_oauth_dcr",
    "mcp_allow_external_chatter_messages": "allow_external_chatter_messages",
    "mcp_allow_attachment_download_links": "allow_attachment_download_links",
}


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # Valeurs par défaut durcies des réglages d'origine (affichage du formulaire quand
    # le paramètre n'existe pas encore ; l'installation pose aussi les paramètres).
    mcp_enable_oauth = fields.Boolean(
        default=False,
        help="Lets AI clients such as Claude.ai or ChatGPT connect after the user logs "
        "in to Odoo; API keys work either way. When this is off, the OAuth routes and "
        "discovery documents answer HTTP 404. Off after installation.",
    )
    mcp_enable_rate_limiting = fields.Boolean(
        default=True,
        help="Limits the requests per minute of each user on the MCP routes. Each Odoo "
        "worker counts on its own. On after installation.",
    )

    mcp_allow_oauth_dcr = fields.Boolean(
        string="Allow Dynamic Client Registration",
        config_parameter=PARAM_PREFIX + "allow_oauth_dcr",
        default=True,
        help="Lets any AI client register itself on /mcp/oauth/register before the "
        "OAuth login. When this is off, only the OAuth clients created by an "
        "administrator can connect: the registration address answers HTTP 404 and "
        "is no longer advertised in the OAuth discovery document.",
    )
    mcp_allow_external_chatter_messages = fields.Boolean(
        string="Allow Chatter Comments to Partners",
        config_parameter=PARAM_PREFIX + "allow_external_chatter_messages",
        default=False,
        help="Lets the post_message tool post comments that notify the followers and "
        "send messages to the contacts given by the AI client, which can email "
        "customers. When this is off, the tool only posts internal notes.",
    )
    mcp_allow_attachment_download_links = fields.Boolean(
        string="Allow Attachment Download Links",
        config_parameter=PARAM_PREFIX + "allow_attachment_download_links",
        default=True,
        help="Lets the read_attachment tool create download links that work without "
        "an Odoo login until they expire. When this is off, attachments are only "
        "read inline (text and images).",
    )

    mcp_reconcile_available = fields.Boolean(
        compute="_compute_mcp_reconcile_available",
    )
    mcp_reconcile_company_ids = fields.Many2many(
        "res.company",
        "mcp_config_settings_reconcile_company_rel",
        string="Bank Reconciliation Companies",
        help="Companies whose bank statement lines can be reconciled through MCP "
        "(operation mcp_reconcile of the call_model_method tool). Empty: none. The "
        "user must also be a Bookkeeper and have Allow Method Calls on the model "
        "account.bank.statement.line.",
    )

    @api.depends("company_id")
    def _compute_mcp_reconcile_available(self):
        available = self.env["mcp.mixin"]._mcp_reconcile_available()
        for settings in self:
            settings.mcp_reconcile_available = available

    @api.model
    def get_values(self):
        res = super().get_values()
        company_ids = self.env["mcp.enabled.model"].sudo()._mcp_reconcile_company_ids()
        companies = self.env["res.company"].browse(company_ids).exists()
        res["mcp_reconcile_company_ids"] = [fields.Command.set(companies.ids)]
        return res

    def set_values(self):
        res = super().set_values()
        # Un booléen faux supprimerait le paramètre et le lecteur reprendrait sa valeur
        # par défaut : on écrit donc toujours "True" ou "False" explicitement.
        params = self.env["ir.config_parameter"].sudo()
        for field_name, key in UPGRADE_PARAMS.items():
            params.set_param(PARAM_PREFIX + key, str(self[field_name]))
        params.set_param(
            PARAM_PREFIX + RECONCILE_COMPANIES_KEY,
            ",".join(
                str(company_id) for company_id in self.mcp_reconcile_company_ids.ids
            ),
        )
        self.env.registry.clear_cache()
        return res
