import './LiveUserCount.scss'

import { useActions, useValues } from 'kea'
import { useEffect } from 'react'

import { IconPerson, IconVideoCamera } from '@posthog/icons'
import { Tooltip } from '@posthog/lemon-ui'

import { usePageVisibility } from 'lib/hooks/usePageVisibility'
import { cn } from 'lib/utils/css-classes'
import { humanFriendlyLargeNumber, humanFriendlyNumber } from 'lib/utils/numbers'
import { pluralize } from 'lib/utils/strings'
import { teamLogic } from 'scenes/teamLogic'

import { LiveUserCountLogicProps, liveUserCountLogic } from './liveUserCountLogic'

interface LiveUserCountTooltipContentProps {
    pollIntervalMs?: number
    showUpdatedTimeInTooltip?: boolean
}

function LiveUserCountTooltipContent({
    pollIntervalMs,
    showUpdatedTimeInTooltip,
}: LiveUserCountTooltipContentProps): JSX.Element | null {
    const { currentTeam } = useValues(teamLogic)
    const logicProps: LiveUserCountLogicProps = { pollIntervalMs }
    const { statsUpdatedSecondsAgo, liveUserCount } = useValues(liveUserCountLogic(logicProps))
    const { setIsHovering } = useActions(liveUserCountLogic(logicProps))

    useEffect(() => {
        setIsHovering(true)
        return () => setIsHovering(false)
    }, [setIsHovering])

    if (liveUserCount == null) {
        return null
    }

    const usersOnlineString = `${humanFriendlyNumber(liveUserCount)} ${
        liveUserCount === 1 ? 'user has' : 'users have'
    } been seen recently`
    const inTeamString = currentTeam ? ` in ${currentTeam.name}` : ''
    const updatedString = !showUpdatedTimeInTooltip
        ? null
        : statsUpdatedSecondsAgo === 0
          ? 'updated just now'
          : statsUpdatedSecondsAgo == null
            ? ''
            : `updated ${statsUpdatedSecondsAgo} seconds ago`

    return (
        <div>
            <div>
                {usersOnlineString}
                {inTeamString}
            </div>
            {updatedString && <div>({updatedString})</div>}
        </div>
    )
}

function useLiveCountStream(pollIntervalMs: number = 30000): {
    liveUserCount: number | null
    activeRecordings: number | null
} {
    const { liveUserCount, activeRecordings } = useValues(liveUserCountLogic({ pollIntervalMs }))
    const { pauseStream, resumeStream } = useActions(liveUserCountLogic({ pollIntervalMs }))

    const { isVisible } = usePageVisibility()
    useEffect(() => {
        if (isVisible) {
            resumeStream()
        } else {
            pauseStream()
        }
    }, [isVisible, resumeStream, pauseStream])

    return { liveUserCount, activeRecordings }
}

interface LiveCountPillProps {
    count: number
    icon: React.ReactNode
    dataAttr: string
    label: React.ReactNode
}

function LiveCountPill({ count, icon, dataAttr, label }: LiveCountPillProps): JSX.Element {
    const isActive = count > 0

    return (
        <div
            className={cn(
                'flex items-center gap-1.5 px-2 py-1 rounded-md transition-colors',
                isActive ? 'bg-success-highlight' : 'bg-border-light'
            )}
        >
            <div className={cn('live-user-indicator', isActive ? 'online' : 'offline')} />
            {icon}
            <span className="text-xs font-medium whitespace-nowrap" data-attr={dataAttr}>
                <strong>{humanFriendlyLargeNumber(count)}</strong>
            </span>
            <span className="hidden min-[660px]:inline">{label}</span>
        </div>
    )
}

interface LiveCountProps {
    pollIntervalMs?: number
}

export type LiveUserCountProps = {
    docLink?: string
    showUpdatedTimeInTooltip?: boolean
    dataAttr?: string
} & LiveCountProps

export function LiveUserCount({
    pollIntervalMs = 30000,
    docLink,
    showUpdatedTimeInTooltip = true,
}: LiveUserCountProps): JSX.Element | null {
    const { liveUserCount } = useLiveCountStream(pollIntervalMs)

    return liveUserCount === null ? null : (
        <Tooltip
            title={
                <LiveUserCountTooltipContent
                    pollIntervalMs={pollIntervalMs}
                    showUpdatedTimeInTooltip={showUpdatedTimeInTooltip}
                />
            }
            interactive={!!docLink}
            delayMs={0}
            docLink={docLink}
        >
            <LiveCountPill
                count={liveUserCount}
                icon={<IconPerson className="size-4 shrink-0 min-[660px]:hidden" />}
                dataAttr="web-analytics-live-user-count"
                label="recently online"
            />
        </Tooltip>
    )
}

export function LiveRecordingsCount({ pollIntervalMs = 30000 }: LiveCountProps): JSX.Element | null {
    const { activeRecordings } = useLiveCountStream(pollIntervalMs)

    if (activeRecordings === null) {
        return null
    }

    return (
        <Tooltip
            title={
                activeRecordings == null
                    ? 'Unable to retrieve active recordings count.'
                    : 'Session recordings currently in progress.'
            }
            placement="right"
        >
            <LiveCountPill
                count={activeRecordings}
                icon={<IconVideoCamera className="size-4 shrink-0 min-[660px]:hidden" />}
                dataAttr="live-recordings-count"
                label={`recently active ${pluralize(activeRecordings, 'recording', undefined, false)}`}
            />
        </Tooltip>
    )
}
