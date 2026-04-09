/** @odoo-module */

import { GraphRenderer } from "@web/views/graph/graph_renderer";
import { patch } from "@web/core/utils/patch";

patch(GraphRenderer.prototype, {
    getChartConfig() {
        const config = super.getChartConfig();

        // Target only the Raw Material Price Dashboard
        if (this.model && this.model.metaData && this.model.metaData.resModel === 'raw.material.price.dashboard') {
            if (!config.options.plugins) {
                config.options.plugins = {};
            }
            if (!config.options.plugins.legend) {
                config.options.plugins.legend = {};
            }

            // User requested left-aligned legend items (especially when wrapping)
            config.options.plugins.legend.align = 'start';

            // Ensure labels text alignment is also left (though 'align' usually handles the item placement)
            if (!config.options.plugins.legend.labels) {
                config.options.plugins.legend.labels = {};
            }
            config.options.plugins.legend.labels.textAlign = 'left';
        }

        return config;
    }
});
