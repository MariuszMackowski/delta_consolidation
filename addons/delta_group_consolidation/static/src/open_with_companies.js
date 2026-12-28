import { registry } from "@web/core/registry";
import { user } from "@web/core/user";

/**
 * Tick the given companies in the company selector, then open the next action.
 * The web client ignores `allowed_company_ids` in an action's context.
 */
function openWithCompanies(env, { params }) {
    const activeIds = user.activeCompanies.map((company) => company.id);
    user.activateCompanies([...new Set([...activeIds, ...params.company_ids])], {
        includeChildCompanies: false,
        reload: false,
    });
    return params.next;
}

registry.category("actions").add("delta_group_open_with_companies", openWithCompanies);
